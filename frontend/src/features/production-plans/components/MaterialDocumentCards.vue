<script setup lang="ts">
import { assignmentLabel } from '../api/operations'
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { computed, ref, watch } from 'vue'
import { useHandoffActions } from '../useHandoffActions'
import { useAuthStore } from '@/stores/auth'
import { HANDOFF_LIST_PERMISSIONS, QC_HANDOFF_ACTIONS } from '@/permission/constants'
import { departmentNames } from '@/features/production-departments'
import { operationName } from '@/features/process-designer'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { localFilter } from '@/shared/table/localFilter'
import { readRows, type MaterialDocument } from '../api/materials'
import { usePage } from '../api/usePage'
import { kindLabels, stateLabels, stateColors } from '../materialStatus'
import { shipmentStateLabels, type Shipment } from '../api/salesDispatch'
import ShipmentActions from './ShipmentActions.vue'
import PageControls from './PageControls.vue'

const props = defineProps<{ includeQc: boolean; includeSales: boolean; kinds: Record<string, string> }>()
const emit = defineEmits<{
  view: [row: MaterialDocument]
  receive: [row: MaterialDocument]
  cancel: [row: MaterialDocument]
}>()
const keyword = ref('')
const kind = ref('')
type ShipmentCard = Shipment & { document_type: 'sales_shipment' }
const auth = useAuthStore()
const { canReceive, canCancel } = useHandoffActions()
const canViewPending = props.includeSales || auth.hasPermission([
  ...HANDOFF_LIST_PERMISSIONS.filter(code => code !== 'handoff:history'),
  ...QC_HANDOFF_ACTIONS,
])
const defaultState = canViewPending ? 'active' : 'all'
const state = ref(defaultState)
const states = computed(() => ({
  ...(kind.value !== 'sales_shipment' && canViewPending && { pending: stateLabels.pending }),
  ...(kind.value !== 'sales_shipment' && auth.hasPermission('handoff:history')
    && { confirmed: stateLabels.confirmed, cancelled: stateLabels.cancelled }),
  ...(props.includeSales && (!kind.value || kind.value === 'sales_shipment') && {
    sales_pending: shipmentStateLabels.pending, sales_confirmed: shipmentStateLabels.confirmed,
  }),
}))
watch(states, options => {
  if (!['active', 'all'].includes(state.value) && !Object.hasOwn(options, state.value)) state.value = defaultState
})
const page = usePage((cursor, page_number) => readRows<MaterialDocument | ShipmentCard>('/material-documents', {
  before_no: cursor, page_number, include_qc: props.includeQc, include_sales: props.includeSales, descending: true,
  kind: kind.value || undefined, history: state.value === 'active' ? false : undefined,
  state: state.value === 'active' || state.value === 'all' ? undefined : state.value,
}), [kind, state, () => props.includeQc, () => props.includeSales], 50, 'handoffs')
defineExpose({ refresh: page.refresh })

function materialRoute(row: MaterialDocument, line: MaterialDocument['lines'][number]) {
  const origin = row.from_department_code === 'qc' && line.result_qc ? line.result_qc : line.source_operation
  const target = row.qc_node_code || line.target_operation
  const source = line.source_bin || (origin && operationName(origin)) || departmentNames[row.from_department_code]
  const destination = line.target_bin || (target && operationName(target)) || departmentNames[row.to_department_code]
  if (row.document_type === 'return_transfer') {
    return source + ' → ' + [destination, line.next_step].filter(Boolean).join(' · ')
  }
  return [source, row.process_name].filter(Boolean).join(' · ') + ' → ' + destination
}

const rows = computed(() => localFilter(page.rows.value.map(row => row.document_type === 'sales_shipment'
  ? { ...row, typeLabel: '销售出库', items: row.lines }
  : {
    ...row, typeLabel: kindLabels[row.document_type],
    departments: departmentNames[row.from_department_code] + ' → ' + departmentNames[row.to_department_code],
    items: row.lines.map(line => ({ ...line, route: materialRoute(row, line) })),
  }), keyword.value, [
  'customer_name', 'customer_product_code', 'warehouse_name', 'order_no', 'no', 'plan_no', 'product_code', 'product_name', 'item_code', 'item_name', 'route', 'departments',
  'process_name', 'worker_name', 'request_no', 'assignment_no', 'inspection_result_no', 'typeLabel',
]))
</script>

<template>
  <SearchFilters v-model:search="keyword" aria-label="物料交接筛选"
    :placeholder="includeSales ? '本页搜单号、客户、客编或物料' : '本页搜单号、物料或工序'">
    <ElFormItem>
      <ElSelect v-model="kind" clearable placeholder="全部类型" aria-label="单据类型">
        <ElOption v-for="(label, value) in kinds" :key="value" :value="value" :label="label" />
      </ElSelect>
    </ElFormItem>
    <ElFormItem>
      <ElSelect v-model="state" aria-label="单据状态">
        <ElOption v-if="canViewPending" value="active" label="待办理" />
        <ElOption value="all" label="全部状态" />
        <ElOption v-for="(label, value) in states" :key="value" :value="value" :label="label" />
      </ElSelect>
    </ElFormItem>
    <div class="search-actions">
      <RefreshButton :loading="page.loading.value" @refresh="page.refresh()" />
    </div>
  </SearchFilters>
  <div v-loading="page.loading.value" class="ticket-list">
    <ElEmpty v-if="!page.loading.value && !page.error.value && !rows.length"
      :description="keyword.trim() ? '本页无匹配单据' : '暂无单据'" />
    <template v-for="row in rows" :key="row.no">
      <DataTableCard v-if="row.document_type === 'sales_shipment'" class="ticket">
        <template #title>
          <span class="ticket-title">
            销售出库单
            <ElTag :type="row.state === 'confirmed' ? 'success' : 'primary'">{{ shipmentStateLabels[row.state] }}</ElTag>
            {{ row.customer_name }}
          </span>
        </template>
        <template #actions>
          <ShipmentActions :row="row" card @changed="page.refresh()" />
        </template>
        <div class="ticket-details">
          <div v-for="line in row.items" :key="line.id" class="ticket-line">
            <div class="material">
              <strong>{{ line.customer_product_code }}</strong>
              <span class="muted">订单第 {{ line.order_line_no }} 行</span>
            </div>
            <div class="material">
              <strong>{{ line.warehouse_name }}</strong>
              <span class="muted">{{ formatFactoryCode(line) }}</span>
            </div>
            <strong class="quantity">{{ line.quantity.toLocaleString('zh-CN') }} <small>件</small></strong>
          </div>
        </div>
        <footer class="ticket-meta muted">
          <span>客户单号 {{ row.order_no }}</span>
          <span>出库单号 {{ row.no }}</span>
          <span>开单 {{ formatBusinessDateTime(row.created_at) }}</span>
        </footer>
      </DataTableCard>
      <DataTableCard v-else class="ticket">
        <template #title>
          <span class="ticket-title">
            {{ row.typeLabel }}单
            <ElTag :type="stateColors[row.state]">{{ stateLabels[row.state] }}</ElTag>
          </span>
        </template>
        <template #actions>
          <ElButton v-if="canReceive(row)" type="primary" @click="emit('receive', row)">确认接收</ElButton>
          <ElButton v-if="canCancel(row)" type="danger" plain @click="emit('cancel', row)">取消</ElButton>
        </template>
        <div class="ticket-details">
          <div v-for="line in row.items" :key="line.line_no" class="ticket-line">
            <div class="material">
              <strong>{{ [line.item_code, line.item_name || line.product_name].filter(Boolean).join(' · ') }}</strong>
              <span v-if="line.product_code !== line.item_code" class="muted">{{ [formatFactoryCode(line), line.product_name].filter(Boolean).join(' · ') }}</span>
              <span v-if="line.plan_no" class="muted">计划 {{ line.plan_no }} <ElTag v-if="row.inspection_type === 'freeze'" type="primary" size="small">冻结转仓</ElTag><ElTag v-else-if="line.frozen" type="primary" size="small">已冻结</ElTag></span>
            </div>
            <strong class="route">{{ line.route }}</strong>
            <strong class="quantity">
              <ElTag v-if="row.document_type === 'return_transfer'" size="small"
                :type="line.result_type === 'repair' ? 'warning' : 'success'">{{ line.result_type === 'repair' ? '返修' : '合格' }}</ElTag>
              <template v-if="line.received_quantity != null">
                实收 {{ line.received_quantity.toLocaleString('zh-CN') }} 件
                <ElText v-if="line.received_quantity < line.quantity" type="danger">遗失 {{ line.quantity - line.received_quantity }} 件</ElText>
              </template>
              <template v-else>{{ line.quantity.toLocaleString('zh-CN') }} <small>件</small></template>
            </strong>
          </div>
        </div>
        <p v-if="row.receipt_note" class="receipt-note">接收备注　{{ row.receipt_note }}</p>
        <footer class="ticket-meta muted">
          <ElButton link type="primary" :aria-label="'查看单据 ' + row.no" @click="emit('view', row)">{{ row.no }}</ElButton>
          <span>{{ row.departments }}</span>
          <span v-if="row.assignment_no">{{ assignmentLabel(row.from_department_code) }} {{ row.assignment_no }}</span>
          <span v-if="row.request_no">领料申请 {{ row.request_no }}</span>
          <span v-if="row.created_at !== row.sent_at">开单 {{ row.sent_at ? '' : row.issuer_name }} {{ formatBusinessDateTime(row.created_at) }}</span>
          <span v-if="row.sent_at">发出 {{ row.issuer_name }} {{ formatBusinessDateTime(row.sent_at) }}</span>
          <span v-if="row.received_at">接收 {{ row.receiver_name }} {{ formatBusinessDateTime(row.received_at) }}</span>
        </footer>
      </DataTableCard>
    </template>
  </div>
  <PageControls :page="page" />
</template>

<style scoped>
.ticket-list { display: grid; grid-template-columns: minmax(0, 1fr); gap: 20px; min-height: 80px; }
.ticket { overflow-wrap: anywhere; }
.ticket :deep(.data-table-card__header) { margin-bottom: 16px; }
.ticket-title, .ticket-meta, .material { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; }
.muted { color: var(--erp-text-secondary); font-size: 13px; font-weight: 400; }
.ticket-details { padding: 0 18px; border-radius: 8px; background: var(--el-fill-color-light); }
.ticket-line {
  display: grid;
  grid-template-columns: minmax(0, 4fr) minmax(0, 3fr) auto;
  align-items: center;
  gap: 10px 20px;
  padding: 14px 0;
  font-size: 16px;
}
.ticket-line + .ticket-line { border-top: 1px solid var(--erp-border); }
.material strong { flex-basis: 100%; font-size: 18px; }
.quantity { color: var(--el-color-primary); font-size: 20px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.quantity small { font-size: 13px; font-weight: 500; }
.receipt-note { margin: 12px 18px; white-space: pre-wrap; }
.ticket-meta { margin-top: 14px; }
@media (max-width: 800px) {
  .ticket-line { grid-template-columns: minmax(0, 1fr) auto; }
  .quantity { grid-column: 2; grid-row: 1; }
  .route { grid-column: 1 / -1; }
}
</style>
