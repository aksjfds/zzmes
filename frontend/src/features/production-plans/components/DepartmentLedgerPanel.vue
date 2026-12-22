<script setup lang="ts">
import TableIdentity from '@/shared/table/TableIdentity.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { DialogSummary, DialogTable, DetailDialog, useDialogRequest } from '@/shared/dialog'
import { departmentNames } from '@/features/production-departments'
import { computed, ref, watch } from 'vue'
import { service } from '@/api/request'
import { formatBusinessDateTime, formatTimeCell } from '@/shared/format/dateTime'
import {
  actionLabel, actionOptions, ledgerKinds, type DocumentKind, type LedgerRow, type LedgerContext,
  type Operation, type Line, type MaterialEdge,
} from '../api/operations'
import { readRows } from '../api/materials'
import { usePage } from '../api/usePage'
import PagedTableCard from './PagedTableCard.vue'
import ProductCell from './ProductCell.vue'
import ProductionDocumentPrintDialog from './ProductionDocumentPrintDialog.vue'
import { useAuthStore } from '@/stores/auth'
import ReversalButton from './ReversalButton.vue'
import { operationName } from '@/features/process-designer'

const emit = defineEmits<{ reversed: [] }>()
const keyword = ref('')
const operator = ref('')
const action = ref('')
const dates = ref<[string, string] | null>(null)
const query = ref({})
watch([keyword, operator, action, dates], (_, __, cleanup) => {
  const timer = window.setTimeout(() => {
    query.value = {
      keyword: keyword.value.trim() || undefined, actor_name: operator.value.trim() || undefined,
      ...actionOptions.get(action.value)?.filters, date_from: dates.value?.[0], date_to: dates.value?.[1],
    }
  }, 250)
  cleanup(() => window.clearTimeout(timer))
})
const page = usePage((cursor, page_number) => readRows<LedgerRow>('/operations', { ...query.value, cursor, page_number }), [query])
const { rows, loading } = page
const selected = ref<LedgerRow>()
const auth = useAuthStore()
const printableKinds: readonly DocumentKind[] = [
  'assignment', 'repair', 'processing_record', 'material_request', 'quality_assignment', 'inspection_result',
]
function printableKind(recordKind: string) {
  if (!auth.hasPermission('document:print')) return
  if (recordKind === 'material_request' && auth.user?.role === 'production' && !auth.hasPermission('material-request:view')) return
  if (['inspection_result', 'quality_assignment'].includes(recordKind)
    && (auth.user?.department_code === 'qc' || auth.user?.role === 'planner') && !auth.hasPermission('qc:history')) return
  return printableKinds.find(kind => kind === recordKind)
}

const printRecord = ref<{ kind: DocumentKind; no: string }>()
const context = ref<LedgerContext>()
const settlement = ref(false)
const detailNo = computed(() => settlement.value ? context.value?.settlement_no : selected.value?.no)
function closeDetail() {
  selected.value = undefined
  settlement.value = false
  context.value = undefined
}

const ledgerRows = computed(() => rows.value.map(row => {
  const plans = new Set(row.materials.map(item => item.plan_no).filter(Boolean))
  const products = new Map<string, LedgerRow['materials'][number]>()
  const materials = new Map<string, LedgerRow['materials'][number]>()
  for (const item of row.materials) {
    products.set(JSON.stringify([item.product_code, item.version, item.edition]), item)
    materials.set(JSON.stringify([item.product_code, item.item_code]), item)
  }
  const items = [...materials.values()].slice(0, 2)
  return {
    ...row,
    plan: [...plans].join('、'),
    products,
    record: row.record_no !== row.no && !plans.has(row.record_no) ? row.record_no : '',
    printable: printableKind(row.record_kind),
    items,
    remaining: materials.size - items.length,
  }
}))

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
  if (!selected.value) return { data: [] }
  return readRows<Operation>('/operations/trace', {
    record_kind: selected.value.record_kind, record_no: selected.value.record_no, cursor,
  }, signal)
}, [selected])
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
  <PagedTableCard :page="page" title="操作流水" v-model:search="keyword" search-placeholder="计划号 / 厂编 / 物料编码 / 单号">
    <template #filters>
      <ElSelect v-model="action" clearable filterable placeholder="操作类型">
        <ElOption v-for="[key, option] in actionOptions" :key="key" :value="key" :label="option.label" />
      </ElSelect>
      <ElInput v-model="operator" placeholder="操作人" clearable maxlength="200" />
      <ElDatePicker v-model="dates" type="daterange" range-separator="至" value-format="YYYY-MM-DD" start-placeholder="开始日期" end-placeholder="结束日期" />
    </template>
    <ResizableTable width-key="operations.ledger" :data="ledgerRows" v-loading="loading" row-key="no" empty-text="暂无操作流水">
      <ElTableColumn label="操作内容" min-width="175">
        <template #default="{ row }">
          <ElSpace :size="4">
            <ElTag size="small" :type="row.reversal_ledger_no ? 'info' : 'primary'">{{ actionLabel(row) }}</ElTag>
            <ElTag v-if="row.original_ledger_no === row.no" size="small" type="info">已撤回</ElTag>
          </ElSpace>
          <div v-if="row.record" class="erp-muted">
            <ElButton v-if="row.printable" link type="primary"
              @click="printRecord = { kind: row.printable, no: row.record }">{{ row.record }}</ElButton>
            <template v-else>{{ row.record }}</template>
          </div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="去向" min-width="170">
        <template #default="{ row }">
          <span v-if="!row.routes.length">—</span>
          <div v-for="route in row.routes" :key="route">{{ route }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="plan" label="计划号" class-name="data-reference" min-width="145">
        <template #default="{ row }">{{ row.plan || '—' }}</template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="165">
        <template #default="{ row }">
          <span v-if="!row.products.size">—</span>
          <ProductCell v-for="[key, product] in row.products" :key="key" :product="product" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155">
        <template #default="{ row }">
          <span v-if="!row.items.length">—</span>
          <TableIdentity v-for="(item, index) in row.items" :key="index"
            :primary="item.item_name || item.item_code" :secondary="item.item_code" />
          <span v-if="row.remaining > 0" class="erp-muted">另 {{ row.remaining }} 种</span>
        </template>
      </ElTableColumn>
      <ElTableColumn label="数量" class-name="data-metric" align="right" min-width="85">
        <template #default="{ row }">{{ row.quantity ?? '—' }}</template>
      </ElTableColumn>
      <ElTableColumn prop="actor_name" label="操作人" min-width="100">
        <template #default="{ row }">{{ row.actor_name || '—' }}</template>
      </ElTableColumn>
      <ElTableColumn prop="operated_at" label="操作时间" :formatter="formatTimeCell" min-width="165" />
      <ElTableColumn label="操作" :show-overflow-tooltip="false" width="126" fixed="right">
        <template #default="{ row }">
          <ElButton link type="primary" @click="selected = row">详情</ElButton>
          <ReversalButton v-if="row.can_reverse && auth.hasPermission('ledger:reverse')" :operation="row" @reversed="page.refresh(); emit('reversed')" />
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <ProductionDocumentPrintDialog v-if="printRecord" :title="ledgerKinds[printRecord.kind]" :kind="printRecord.kind"
    :number="printRecord.no" @closed="printRecord = undefined" />
  <DetailDialog :model-value="!!selected" :title="selected ? actionLabel(selected) + '详情' : '流水详情'" @closed="closeDetail" size="xl">
    <DialogSummary v-if="selected" :items="{
      ...(!['purchase_receipt', 'manual_stock'].includes(selected.record_kind) && { 业务单号: selected.record_no, 单据类型: ledgerKinds[selected.record_kind] }),
      流水号: selected.no,
      ...(selected.department_code && { 部门: departmentNames[selected.department_code] }),
      操作人: selected.actor_name, 操作时间: formatBusinessDateTime(selected.operated_at),
    }" />
    <ElDescriptions v-if="selected" :column="3">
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
    <DialogTable v-if="selected?.materials.length && !context?.flows.length" :rows="selected.materials">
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
    <p v-if="selected?.receipt_note">{{ selected.record_kind === 'manual_stock' ? '备注' : '接收备注' }}　{{ selected.receipt_note }}</p>
    <p v-if="selected?.reversal_reason">原流水 {{ selected.original_ledger_no }} · 撤回流水 {{ selected.reversal_ledger_no }} · 撤回原因 {{ selected.reversal_reason }}</p>
    <PagedTableCard v-if="lineRows.length || lines.error.value || lines.loading.value || context?.settlement_no" embedded :page="lines" title="数量变化">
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
          <template #default="{ row }">{{ row.stock_in_operation_id ? '工序内' : row.stock_in_warehouse_id ? '在仓' : '—' }}</template>
        </ElTableColumn>
        <ElTableColumn prop="quantity_delta" label="实物变化" />
        <ElTableColumn v-if="lineRows.some(line => line.receipt_lost_quantity)" prop="receipt_lost_quantity" label="接收遗失" />
        <ElTableColumn v-if="lineRows.some(line => line.reserved_quantity_delta)" prop="reserved_quantity_delta" label="预占变化" />
        <ElTableColumn v-if="lineRows.some(line => line.delivered_quantity_delta)" prop="delivered_quantity_delta" label="已交货变化" />
        <ElTableColumn label="追溯" width="118"><template #default="{ row }">
          <ElButton v-if="row.quantity_delta" link type="primary" @click="trace(row.id, 'sources')">来源</ElButton>
          <ElButton v-if="row.quantity_delta" link type="primary" @click="trace(row.id, 'consumers')">去向</ElButton>
        </template></ElTableColumn>
      </DialogTable>
    </PagedTableCard>
    <section v-if="lineId">
      <PagedTableCard embedded :page="edges" :title="direction === 'sources' ? '物料来源' : '物料去向'">
        <DialogTable :rows="edgeRows" row-key="id" v-loading="edges.loading.value">
          <ElTableColumn label="来源行"><template #default="{ row }"><ElButton link @click="trace(row.source_ledger_line_id, 'sources')">查看来源</ElButton></template></ElTableColumn>
          <ElTableColumn label="产出行"><template #default="{ row }"><ElButton v-if="row.output_ledger_line_id" link @click="trace(row.output_ledger_line_id, 'consumers')">查看去向</ElButton></template></ElTableColumn>
          <ElTableColumn prop="quantity" label="数量" />
        </DialogTable>
      </PagedTableCard>
    </section>
    <PagedTableCard v-if="recordRows.length > 1 || records.error.value || records.current.value > 1" embedded :page="records" title="同单操作">
      <DialogTable :rows="recordRows" row-key="no">
        <ElTableColumn prop="no" label="流水号" />
        <ElTableColumn label="操作内容">
          <template #default="{ row }">{{ actionLabel({ ...row, move_type: selected?.move_type }) }}</template>
        </ElTableColumn>
        <ElTableColumn prop="actor_name" label="操作人" />
        <ElTableColumn prop="operated_at" label="时间" :formatter="formatTimeCell" />
      </DialogTable>
    </PagedTableCard>
  </DetailDialog>
</template>
