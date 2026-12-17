<script setup lang="ts">
import { DetailDialog, useDialogRequest } from '@/shared/dialog'
import { departmentNames } from '@/features/production-departments'
import { computed, ref, watch } from 'vue'
import { service } from '@/api/request'
import { formatBusinessDateTime, formatTimeCell } from '@/shared/format/dateTime'
import { actionLabel, actionOptions, type LedgerRow, type LedgerContext, ledgerKinds, type Operation, type Line, type MaterialEdge } from '../api/operations'
import { readRows } from '../api/materials'
import { usePage } from '../api/usePage'
import PagedTableCard from './PagedTableCard.vue'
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
const context = ref<LedgerContext>()
const settlement = ref(false)
const detailNo = computed(() => settlement.value ? context.value?.settlement_no : selected.value?.no)
function closeDetail() {
  selected.value = undefined
  settlement.value = false
  context.value = undefined
}

function singleValue(row: LedgerRow, key: 'plan_no' | 'product_code') {
  const values = new Set(row.materials.map(item => item[key]).filter(Boolean))
  if (values.size > 1) return values.size + (key === 'plan_no' ? ' 个计划' : ' 个产品')
  return [...values][0] || ''
}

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
      <ElSelect v-model="action" clearable filterable placeholder="操作类型" style="width: 150px">
        <ElOption v-for="[key, option] in actionOptions" :key="key" :value="key" :label="option.label" />
      </ElSelect>
      <ElInput v-model="operator" placeholder="操作人" clearable maxlength="200" style="width: 150px" />
      <ElDatePicker v-model="dates" type="daterange" value-format="YYYY-MM-DD" start-placeholder="开始日期" end-placeholder="结束日期" />
    </template>
    <ElTable :data="rows" v-loading="loading" row-key="no" empty-text="暂无操作流水">
      <ElTableColumn prop="operated_at" label="操作时间" :formatter="formatTimeCell" min-width="165" />
      <ElTableColumn prop="actor_name" label="操作人" min-width="118" />
      <ElTableColumn label="计划号 / 厂编" min-width="150">
        <template #default="{ row }">
          {{ singleValue(row, 'plan_no') || singleValue(row, 'product_code') || '—' }}
          <div v-if="singleValue(row, 'plan_no')" class="erp-muted">{{ singleValue(row, 'product_code') }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="140">
        <template #default="{ row }">
          <template v-if="row.materials.length === 1">
            {{ row.materials[0].item_code }}
            <div class="erp-muted">{{ row.materials[0].item_name }}</div>
          </template>
          <template v-else>{{ row.materials.length ? row.materials.length + ' 种物料' : '—' }}</template>
        </template>
      </ElTableColumn>
      <ElTableColumn label="操作内容" min-width="175">
        <template #default="{ row }">
          <ElSpace :size="4">
            <ElTag :type="row.reversal_ledger_no ? 'info' : 'primary'">{{ actionLabel(row) }}</ElTag>
            <ElTag v-if="row.original_ledger_no === row.no" type="info">已撤回</ElTag>
          </ElSpace>
        </template>
      </ElTableColumn>
      <ElTableColumn label="数量" align="right" min-width="85">
        <template #default="{ row }">{{ row.quantity ?? '—' }}</template>
      </ElTableColumn>
      <ElTableColumn label="操作" width="126" fixed="right">
        <template #default="{ row }">
          <ElButton link type="primary" @click="selected = row">详情</ElButton>
          <ReversalButton v-if="row.can_reverse" :operation="row" @reversed="page.refresh(); emit('reversed')" />
        </template>
      </ElTableColumn>
    </ElTable>
  </PagedTableCard>
  <DetailDialog :model-value="!!selected" :title="selected ? actionLabel(selected) + '详情' : '流水详情'" @closed="closeDetail" size="xl">
    <ElDescriptions v-if="selected" :column="3">
      <ElDescriptionsItem label="业务单号">{{ selected.record_no }}</ElDescriptionsItem>
      <ElDescriptionsItem label="单据类型">{{ ledgerKinds[selected.record_kind] }}</ElDescriptionsItem>
      <ElDescriptionsItem label="流水号">{{ selected.no }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="selected.department_code" label="部门">{{ departmentNames[selected.department_code] }}</ElDescriptionsItem>
      <ElDescriptionsItem label="操作人">{{ selected.actor_name }}</ElDescriptionsItem>
      <ElDescriptionsItem label="操作时间">{{ formatBusinessDateTime(selected.operated_at) }}</ElDescriptionsItem>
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
    <ElTable v-if="selected?.materials.length && !context?.flows.length" :data="selected.materials">
      <ElTableColumn prop="plan_no" label="计划号" />
      <ElTableColumn prop="product_code" label="厂编" />
      <ElTableColumn prop="item_code" label="物料编码" />
      <ElTableColumn prop="item_name" label="物料名称" />
      <ElTableColumn v-if="selected.quantity != null" prop="quantity" label="单据数量" />
    </ElTable>
    <ElTable v-if="context?.flows.length" :data="context.flows">
      <ElTableColumn prop="item_code" label="物料" />
      <ElTableColumn label="发出">
        <template #default="{ row }">{{ row.source_bin || (row.source_operation ? operationName(row.source_operation) : departmentNames[context.source || '']) }}</template>
      </ElTableColumn>
      <ElTableColumn label="接收">
        <template #default="{ row }">{{ row.target_bin || (row.target_operation ? operationName(row.target_operation) : departmentNames[context.destination || '']) }}</template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="数量" />
    </ElTable>
    <p v-if="selected?.receipt_note">接收备注　{{ selected.receipt_note }}</p>
    <p v-if="selected?.reversal_reason">原流水 {{ selected.original_ledger_no }} · 撤回流水 {{ selected.reversal_ledger_no }} · 撤回原因 {{ selected.reversal_reason }}</p>
    <PagedTableCard v-if="lineRows.length || lines.error.value || lines.loading.value || context?.settlement_no" embedded :page="lines" title="数量变化">
      <template #actions>
        <ElRadioGroup v-if="context?.settlement_no" v-model="settlement">
          <ElRadioButton :value="false">本次操作</ElRadioButton>
          <ElRadioButton :value="true">加工结算</ElRadioButton>
        </ElRadioGroup>
      </template>
      <ElTable :data="lineRows" row-key="id" v-loading="lines.loading.value">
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
      </ElTable>
    </PagedTableCard>
    <section v-if="lineId">
      <PagedTableCard embedded :page="edges" :title="direction === 'sources' ? '物料来源' : '物料去向'">
        <ElTable :data="edgeRows" row-key="id" v-loading="edges.loading.value">
          <ElTableColumn label="来源行"><template #default="{ row }"><ElButton link @click="trace(row.source_ledger_line_id, 'sources')">查看来源</ElButton></template></ElTableColumn>
          <ElTableColumn label="产出行"><template #default="{ row }"><ElButton v-if="row.output_ledger_line_id" link @click="trace(row.output_ledger_line_id, 'consumers')">查看去向</ElButton></template></ElTableColumn>
          <ElTableColumn prop="quantity" label="数量" />
        </ElTable>
      </PagedTableCard>
    </section>
    <PagedTableCard v-if="recordRows.length > 1 || records.error.value || records.current.value > 1" embedded :page="records" title="同单操作">
      <ElTable :data="recordRows" row-key="no">
        <ElTableColumn prop="no" label="流水号" />
        <ElTableColumn label="操作内容">
          <template #default="{ row }">{{ actionLabel({ ...row, move_type: selected?.move_type }) }}</template>
        </ElTableColumn>
        <ElTableColumn prop="actor_name" label="操作人" />
        <ElTableColumn prop="operated_at" label="时间" :formatter="formatTimeCell" />
      </ElTable>
    </PagedTableCard>
  </DetailDialog>
</template>
