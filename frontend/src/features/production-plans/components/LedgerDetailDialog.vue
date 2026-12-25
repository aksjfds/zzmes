<script setup lang="ts">
import { computed, onActivated, ref, watch } from 'vue'
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { DialogSummary, DialogTable, DetailDialog, useDialogRequest } from '@/shared/dialog'
import { departmentNames } from '@/features/production-departments'
import { formatBusinessDateTime, formatTimeCell } from '@/shared/format/dateTime'
import { service } from '@/api/request'
import { operationName } from '@/features/process-designer'
import {
  actionLabel, ledgerDocumentLabel, type LedgerRow, type LedgerContext,
  type Operation, type Line, type MaterialEdge,
} from '../api/operations'
import { readRows } from '../api/materials'
import { usePage } from '../api/usePage'
import PagedTableCard from './PagedTableCard.vue'
import ProductCell from './ProductCell.vue'

const props = defineProps<{ selected: LedgerRow }>()
const emit = defineEmits<{ closed: [] }>()
// 关闭时卸载弹窗，保留当前流水的分页和正在加载的查询。
const visible = ref(true)
onActivated(() => { visible.value = true })
function closeDetail() {
  visible.value = false
  emit('closed')
}
const context = ref<LedgerContext>()
const settlement = ref(false)
const detailNo = computed(() => settlement.value ? context.value?.settlement_no : props.selected.no)

const lineId = ref<number>()
const direction = ref<'sources' | 'consumers'>('sources')
const startLines = useDialogRequest()
const startRecords = useDialogRequest()
const startEdges = useDialogRequest()
const lines = usePage<Line>(async cursor => {
  const signal = startLines()
  if (!detailNo.value) return { data: [] }
  const { data } = await service.get<{ data: { context: LedgerContext; lines: Line[]; next_line_no: number | null } }>('/operations/detail', {
    signal, params: { ledger_no: detailNo.value, after_line_no: cursor },
  })
  if (!signal.aborted && !settlement.value) context.value = data.data.context
  return { data: data.data.lines, next_after_id: data.data.next_line_no }
}, [detailNo])
const records = usePage(async cursor => {
  const signal = startRecords()
  return readRows<Operation>('/operations/trace', {
    record_kind: props.selected.record_kind, record_no: props.selected.record_no, cursor,
  }, signal)
})
const edges = usePage<MaterialEdge>(async cursor => {
  const signal = startEdges()
  if (!lineId.value) return { data: [] }
  return (await service.get<{data: MaterialEdge[]; next_after_edge_id: number | null}>('/operations/material-trace', {
    signal, params: { ledger_line_id: lineId.value, direction: direction.value, after_edge_id: cursor },
  })).data
}, [lineId, direction])
const lineRows = lines.rows
const recordRows = records.rows
const edgeRows = edges.rows
watch(detailNo, () => { lineId.value = undefined })
function trace(id: number, target: 'sources' | 'consumers') {
  lineId.value = id
  direction.value = target
}
</script>
<template>
  <DetailDialog v-if="visible" :title="actionLabel(selected) + '详情'" @closed="closeDetail" size="xl">
    <DialogSummary v-loading="!context && lines.loading.value" :items="{
      ...(!['purchase_receipt', 'manual_stock', 'warehouse_transfer'].includes(selected.record_kind) && { 业务单号: selected.record_no, 单据类型: ledgerDocumentLabel(selected) }),
      流水号: selected.no,
      ...(selected.department_code && { 部门: departmentNames[selected.department_code] }),
      操作人: selected.actor_name, 操作时间: formatBusinessDateTime(selected.operated_at),
    }" />
    <ElDescriptions :column="3">
      <ElDescriptionsItem v-if="context?.warehouse_name" label="仓位">{{ context.warehouse_name }}</ElDescriptionsItem>
      <template v-if="context?.purchase_no">
        <ElDescriptionsItem label="采购记录">{{ context.purchase_no }}</ElDescriptionsItem>
        <ElDescriptionsItem label="仓位">{{ context.warehouse_code }}</ElDescriptionsItem>
        <ElDescriptionsItem label="采购数量">{{ context.purchased }}</ElDescriptionsItem>
        <ElDescriptionsItem label="接收数量">{{ context.received }}</ElDescriptionsItem>
        <ElDescriptionsItem label="实收数量">{{ context.accepted }}</ElDescriptionsItem>
        <ElDescriptionsItem label="退货数量">{{ context.returned }}</ElDescriptionsItem>
        <ElDescriptionsItem v-if="context.note" label="备注">{{ context.note }}</ElDescriptionsItem>
      </template>
      <ElDescriptionsItem v-if="context?.worker" :label="selected.department_code === 'outsource' ? '加工商' : '工人'">{{ context.worker }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="context?.process" label="工艺">{{ context.process }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="context?.inspector" label="质检工人">{{ context.inspector }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="context?.inspection_no" label="送检单">{{ context.inspection_no }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="context?.request_no" label="领料申请">{{ context.request_no }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="context?.processing_no" label="加工记录">{{ context.processing_no }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="context?.settlement_no" label="结算流水">{{ context.settlement_no }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="selected.action_kind.endsWith('_receive')" label="实收数量">{{ selected.quantity }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="context?.target_operation" label="流向">
        {{ context.source_bin || operationName(context.source_operation || '') }} → {{ operationName(context.target_operation) }}
      </ElDescriptionsItem>
      <ElDescriptionsItem v-if="context?.passed != null" label="结果" :span="3">
        合格 {{ context.passed }}　返修 {{ context.repair }}　报废 {{ context.scrap }}　遗失 {{ context.lost }}
      </ElDescriptionsItem>
    </ElDescriptions>
    <DialogTable v-if="selected.materials.length && !context?.flows.length" :rows="selected.materials">
      <ElTableColumn prop="plan_no" label="计划号" />
      <ElTableColumn label="厂编" min-width="165">
        <template #default="{ row }"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn prop="item_code" label="物料编码" />
      <ElTableColumn prop="item_name" label="物料名称" />
      <ElTableColumn v-if="selected.quantity != null && !context?.purchase_no" prop="quantity" label="单据数量" />
    </DialogTable>
    <DialogTable v-if="context?.flows.length" :rows="context.flows">
      <ElTableColumn prop="item_code" label="物料" />
      <ElTableColumn label="发出">
        <template #default="{ row }">{{ row.source_bin || (row.source_operation ? operationName(row.source_operation) : departmentNames[context.source || '']) }}</template>
      </ElTableColumn>
      <ElTableColumn label="接收">
        <template #default="{ row }">{{ row.target_bin || (row.target_operation ? operationName(row.target_operation) : departmentNames[context.destination || '']) }}</template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="数量" />
    </DialogTable>
    <p v-if="selected.receipt_note">{{ selected.record_kind === 'manual_stock' ? '备注' : '接收备注' }}　{{ selected.receipt_note }}</p>
    <p v-if="selected.reversal_reason">原流水 {{ selected.original_ledger_no }} · 撤回流水 {{ selected.reversal_ledger_no }} · 撤回原因 {{ selected.reversal_reason }}</p>
    <PagedTableCard v-if="lineRows.length || lines.error.value || context?.settlement_no" embedded :page="lines" title="数量变化">
      <template #filters>
        <SearchFilters v-if="context?.settlement_no" aria-label="数量变化范围">
          <ElSelect v-model="settlement" aria-label="数量变化范围">
            <ElOption :value="false" label="本次操作" />
            <ElOption :value="true" label="加工结算" />
          </ElSelect>
        </SearchFilters>
      </template>
      <DialogTable :rows="lineRows" row-key="id" v-loading="lines.loading.value">
        <ElTableColumn label="位置">
          <template #default="{ row }">{{ row.stock_in_operation_id ? '工序内' : row.stock_in_warehouse_id ? '在仓' : row.stock_in_document_id ? '在单' : '—' }}</template>
        </ElTableColumn>
        <ElTableColumn prop="quantity_delta" label="实物变化" />
        <ElTableColumn v-if="lineRows.some(line => line.receipt_lost_quantity)" prop="receipt_lost_quantity" label="接收遗失" />
        <ElTableColumn v-if="lineRows.some(line => line.delivered_quantity_delta)" prop="delivered_quantity_delta" label="已交货变化" />
        <ElTableColumn label="追溯" width="118" class-name="table-actions" :show-overflow-tooltip="false"><template #default="{ row }">
          <ElButton v-if="row.quantity_delta" link type="primary" @click="trace(row.id, 'sources')">来源</ElButton>
          <ElButton v-if="row.quantity_delta" link type="primary" @click="trace(row.id, 'consumers')">去向</ElButton>
        </template></ElTableColumn>
      </DialogTable>
    </PagedTableCard>
    <section v-if="lineId">
      <PagedTableCard embedded :page="edges" :title="direction === 'sources' ? '物料来源' : '物料去向'">
        <DialogTable :rows="edgeRows" row-key="id" v-loading="edges.loading.value">
          <ElTableColumn label="来源行" class-name="table-actions" :show-overflow-tooltip="false"><template #default="{ row }"><ElButton link @click="trace(row.source_ledger_line_id, 'sources')">查看来源</ElButton></template></ElTableColumn>
          <ElTableColumn label="产出行" class-name="table-actions" :show-overflow-tooltip="false"><template #default="{ row }"><ElButton v-if="row.output_ledger_line_id" link @click="trace(row.output_ledger_line_id, 'consumers')">查看去向</ElButton></template></ElTableColumn>
          <ElTableColumn prop="quantity" label="数量" />
        </DialogTable>
      </PagedTableCard>
    </section>
    <PagedTableCard v-if="recordRows.length > 1 || records.error.value || records.current.value > 1" embedded :page="records" title="同单操作">
      <DialogTable :rows="recordRows" row-key="no">
        <ElTableColumn prop="no" label="流水号" />
        <ElTableColumn label="操作内容">
          <template #default="{ row }">{{ actionLabel({ ...row, move_type: selected.move_type }) }}</template>
        </ElTableColumn>
        <ElTableColumn prop="actor_name" label="操作人" />
        <ElTableColumn prop="operated_at" label="时间" :formatter="formatTimeCell" />
      </DialogTable>
    </PagedTableCard>
  </DetailDialog>
</template>
