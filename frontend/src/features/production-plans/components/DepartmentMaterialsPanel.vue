<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import PlanActionButton from './PlanActionButton.vue'
import RouteNeighbors from './RouteNeighbors.vue'
import ProductCell from './ProductCell.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import CompletedProcessTags from '@/shared/table/CompletedProcessTags.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { operationName } from '@/features/process-designer'
import { departmentNames } from '@/features/production-departments'
import { readRows, type Bin, type FreezeMaterial, type QualityMaterial, type TransferMaterial, type WarehouseStock } from '../api/materials'
import { usePage } from '../api/usePage'
import SalesDispatchRecordsCard from './SalesDispatchRecordsCard.vue'
import WarehouseTransferDialog from './WarehouseTransferDialog.vue'
import StockEntryDialog from './StockEntryDialog.vue'
import PurchaseReceiptDialog from './PurchaseReceiptDialog.vue'
import QualityInboundDialog from '../execution/QualityInboundDialog.vue'
import FreezeTransferDialog from '../execution/FreezeTransferDialog.vue'
import TransferDialog from '../execution/TransferDialog.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import PageControls from './PageControls.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { localFilter } from '@/shared/table/localFilter'
import { kindLabels, stateColors, stateLabels, workStatus } from '../materialStatus'

type Material = TransferMaterial & {
  frozen: boolean
  can_freeze_transfer: boolean
  scrap_result_nos: string[]
  scrap_quantity: number
  upstream: string[]; downstream: string[]
  product_name: string
  department_code: string | null
  document_type: keyof typeof kindLabels | null
  location_type: string; warehouse_code: string | null
  source_department_code: string | null; target_department_code: string | null
  source_warehouse_code: string | null; target_warehouse_code: string | null
  source_warehouse_name: string | null; target_warehouse_name: string | null
  document_no: string | null; work_status: string | null; quality_status: string; quantity: number
  completed_processes: { process_name: string }[]
}
type MaterialSummary = Pick<Material, 'id' | 'item_code' | 'item_name' | 'product_name' | 'product_code' | 'version' | 'edition' | 'quantity'>
const props = defineProps<{ departmentCode: string }>()
const isWarehouse = props.departmentCode === 'warehouse'
const auth = useAuthStore()
const planner = auth.user?.role === 'planner'
const locations = [
  { key: 'operation', label: '工序内', allowed: !isWarehouse && auth.hasPermission('material:view') },
  { key: 'warehouse', label: '库存', allowed: (isWarehouse || planner) && auth.hasPermission('stock:view') },
  { key: 'document', label: '在单物料', allowed: !isWarehouse && auth.hasPermission('material:document') },
  { key: 'sales', label: '销售出库', allowed: planner && auth.hasPermission('sales:records') },
  { key: 'summary', label: '全厂总量', allowed: planner && auth.hasPermission('stock:summary') },
].filter(item => item.allowed)
const location = ref(locations[0]?.key)
const searchPlaceholder = computed(() => {
  if (location.value === 'operation') return '本页搜计划号、厂编或物料'
  if (location.value === 'document') return '本页搜单号、厂编或物料'
  if (location.value === 'warehouse') return '本页搜厂编、物料或仓位'
  return '本页搜厂编或物料'
})
const warehouse = ref('')
const summary = computed(() => location.value === 'summary')
const inStock = computed(() => location.value === 'warehouse')
const binPage = usePage<Bin>(async () => {
  if (!isWarehouse && !planner) return { data: [] }
  if (!auth.hasPermission(['stock:view', 'warehouse:manual-stock'])) return { data: [] }
  const result = await readRows<Bin>('/warehouse-stock/bins')
  const allowed = auth.user?.warehouse_codes
  return { data: planner ? result.data : result.data.filter(bin =>
    bin.department_code === props.departmentCode && (allowed == null || allowed.includes(bin.code))) }
})
const { rows: bins, loading: binsLoading, error: binsError } = binPage
const page = usePage<MaterialSummary>(async (cursor, page_number) => {
  if (summary.value) return readRows<MaterialSummary>('/materials/summary', { cursor, page_number })
  if (inStock.value) {
    const result = await readRows<WarehouseStock>('/warehouse-stock', {
      after_id: cursor, page_number, limit: 50, warehouse_code: warehouse.value || undefined,
    })
    return { ...result, data: result.data.map(row => ({ ...row, id: row.stock_in_warehouse_id })) }
  }
  if (!location.value || location.value === 'sales') return { data: [] }
  return readRows<Material>('/materials/current', {
    cursor, page_number, location_type: location.value,
  })
}, [location, warehouse], 50, 'materials')
const { rows, loading } = page
const movingStock = ref<WarehouseStock>()
const canTransfer = computed(() => isWarehouse && inStock.value && !planner && auth.hasPermission('warehouse:transfer'))
const destinations = computed(() => new Map(bins.value.map(source => [
  source.code, bins.value.filter(target => target.code !== source.code &&
    target.purpose === source.purpose && (source.purpose === 'material' || source.purpose === 'finished')),
])))
function options(row: WarehouseStock) {
  if (row.freeze_task_id != null || row.quality_status === 'scrap' || row.quantity <= 0) return []
  return destinations.value.get(row.warehouse_code) ?? []
}
const registering = ref(false)
function stockRegistered(code: string) {
  keyword.value = ''
  if (warehouse.value === code) void page.refresh()
  else warehouse.value = code
}
const purchasing = ref(false)
const scrapping = ref<QualityMaterial>()
function openScrap(row: Material) {
  scrapping.value = {
    ...row, result_type: 'scrap', result_nos: row.scrap_result_nos, quantity: row.scrap_quantity,
    repair_balance_id: row.scrap_quantity > 0 && !row.scrap_result_nos.length ? row.id : undefined,
    plan_nos: row.plan_no ? [row.plan_no] : [], frozen_plan_nos: row.frozen && row.plan_no ? [row.plan_no] : [],
  }
}
const freezing = ref<FreezeMaterial>()
const transferring = ref<TransferMaterial>()
function transferSaved() {
  freezing.value = undefined
  transferring.value = undefined
  void page.refresh()
}
const keyword = ref('')
watch(location, () => {
  keyword.value = ''
})
const visibleRows = computed(() => localFilter(rows.value, keyword.value, [
  'plan_no', 'product_code', 'product_name', 'version', 'edition', 'item_code', 'item_name', 'document_no', 'warehouse_name', 'warehouse_code',
  'source_warehouse_name', 'target_warehouse_name',
]))
</script>
<template>
  <SalesDispatchRecordsCard v-if="location === 'sales'" read-only>
    <template #filters>
      <ElSelect v-model="location" aria-label="物料范围">
        <ElOption v-for="item in locations" :key="item.key" :value="item.key" :label="item.label" />
      </ElSelect>
    </template>
  </SalesDispatchRecordsCard>
  <DataTableCard v-else :search="location ? keyword : undefined" :search-placeholder="searchPlaceholder" @update:search="keyword = $event">
    <template #title>{{ isWarehouse ? location ? '库存' : '入库' : '物料' }}</template>
    <template #actions>
      <ElButton v-if="isWarehouse && auth.hasPermission('warehouse:manual-stock')" type="primary" :disabled="binsLoading || !!binsError"
        @click="registering = true">登记入库</ElButton>
      <ElButton v-if="isWarehouse && auth.hasPermission('warehouse:purchase-receive')" type="primary" @click="purchasing = true">外购入库</ElButton>
      <RefreshButton v-if="location" :loading="loading" @refresh="page.refresh" />
    </template>
    <template #filters>
      <ElSelect v-if="locations.length > 1" v-model="location" aria-label="物料范围">
        <ElOption v-for="item in locations" :key="item.key" :value="item.key" :label="item.label" />
      </ElSelect>
      <ElFormItem v-if="inStock">
        <ElSelect v-model="warehouse" :loading="binsLoading" clearable filterable placeholder="全部仓位">
          <ElOption v-for="bin in bins" :key="bin.code" :value="bin.code" :label="bin.name + ' · ' + bin.code" />
        </ElSelect>
      </ElFormItem>
    </template>
    <LoadErrorAlert v-if="inStock || isWarehouse" title="仓位加载失败" :message="binsError" :loading="binsLoading" @retry="binPage.refresh" />
    <ResizableTable v-if="location" :width-key="'materials.' + location + (inStock ? '.stock' : '')" :data="visibleRows" v-loading="loading" row-key="id" empty-text="无匹配物料">
      <ElTableColumn v-if="inStock" label="仓位" min-width="145">
        <template #default="{ row }">
          <TableIdentity :primary="row.warehouse_name" :secondary="row.warehouse_code" />
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" prop="plan_no" class-name="data-reference" label="计划号" min-width="145" />
      <ElTableColumn v-if="location === 'document'" label="单据" min-width="145">
        <template #default="{ row }">
          <TableIdentity :primary="kindLabels[row.document_type as keyof typeof kindLabels] + '单'" :secondary="row.document_no" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="175">
        <template #default="{ row }"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155">
        <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
      </ElTableColumn>
      <ElTableColumn v-if="planner && location === 'operation'" label="部门" min-width="110">
        <template #default="{ row }">{{ departmentNames[row.department_code] }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" label="工序" min-width="95">
        <template #default="{ row }">{{ operationName(row.operation_node_code) }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" label="上游 / 下游" min-width="145">
        <template #default="{ row }"><RouteNeighbors :upstream="row.upstream" :downstream="row.downstream" /></template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'document'" label="流向" min-width="190">
        <template #default="{ row }">
          {{ row.source_warehouse_name || row.source_warehouse_code || departmentNames[row.source_department_code] }}
          → {{ row.target_warehouse_name || row.target_warehouse_code || departmentNames[row.target_department_code] }}
        </template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" class-name="data-metric" label="数量" min-width="85" align="right" />
      <ElTableColumn v-if="inStock" label="已加工工序" min-width="160">
        <template #default="{ row }"><CompletedProcessTags :names="row.completed_operation_names ?? []" /></template>
      </ElTableColumn>
      <ElTableColumn v-if="inStock" label="已加工工艺" min-width="160">
        <template #default="{ row }"><CompletedProcessTags :names="row.completed_process_names ?? []" /></template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" label="已加工" min-width="150">
        <template #default="{ row }">
          <CompletedProcessTags :names="(row as Material).completed_processes.map(p => p.process_name)" />
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" label="状态" min-width="185">
        <template #default="{ row }">
          <ElTag size="small" :type="row.work_status === 'idle' ? 'info' : 'primary'">{{ workStatus[row.work_status] }}</ElTag>
          <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'document'" label="状态" min-width="205" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <div class="table-tags">
            <ElTag v-if="row.document_type === 'return_transfer'" size="small"
              :type="row.quality_status === 'repair' ? 'warning' : 'success'">{{ row.quality_status === 'repair' ? '返修' : '合格' }}</ElTag>
            <ElTag size="small" :type="stateColors.pending">
              {{ stateLabels.pending }}
            </ElTag>
            <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag>
          </div>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="canTransfer" label="操作" fixed="right" width="96" class-name="table-actions">
        <template #default="{ row }">
          <ElButton v-if="options(row).length" link type="primary" :disabled="loading" @click="movingStock = row">转仓</ElButton>
          <span v-else class="erp-muted">—</span>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation' && !planner && auth.hasPermission(['handoff:create', 'handoff:scrap-in', 'material:freeze-transfer'])" label="操作" width="105" fixed="right" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <ElButton v-if="row.scrap_quantity > 0 && auth.hasPermission('handoff:scrap-in')" link type="primary" :disabled="loading" @click="openScrap(row)">报废入库</ElButton>
          <ElButton v-else-if="row.frozen && row.can_freeze_transfer && auth.hasPermission('material:freeze-transfer')"
            link type="primary" :disabled="loading" @click="freezing = row">转仓</ElButton>
          <PlanActionButton v-else-if="row.transfer_quantity > 0 && auth.hasPermission('handoff:create')" :frozen="row.frozen" link :disabled="loading" @click="transferring = row">移料</PlanActionButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
    <PageControls v-if="location" :page="page" />
  </DataTableCard>
  <WarehouseTransferDialog v-if="canTransfer && movingStock" :stock="movingStock" :bins="options(movingStock)"
    @close="movingStock = undefined" @saved="page.refresh()" />
  <StockEntryDialog v-if="registering" :bins="bins" :initial-bin="warehouse" @close="registering = false" @saved="stockRegistered" />
  <PurchaseReceiptDialog v-if="purchasing" :initial-bin="warehouse" @close="purchasing = false" @saved="page.refresh()" />
  <QualityInboundDialog v-if="scrapping" :row="scrapping" @close="scrapping = undefined" @saved="page.refresh()" />
  <FreezeTransferDialog v-if="freezing" :material="freezing" @close="freezing = undefined" @saved="transferSaved" />
  <TransferDialog v-if="transferring" :material="transferring" @close="transferring = undefined" @saved="transferSaved" />
</template>
