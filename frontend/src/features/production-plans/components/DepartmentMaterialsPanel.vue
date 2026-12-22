<script setup lang="ts">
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
import { readRows, type Bin, type QualityMaterial, type TransferMaterial, type WarehouseStock } from '../api/materials'
import { usePage } from '../api/usePage'
import SalesDispatchRecordsCard from './SalesDispatchRecordsCard.vue'
import StockEntryDialog from './StockEntryDialog.vue'
import PurchaseReceiptDialog from './PurchaseReceiptDialog.vue'
import QualityInboundDialog from '../execution/QualityInboundDialog.vue'
import TransferDialog from '../execution/TransferDialog.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import PageControls from './PageControls.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { localFilter } from '@/shared/table/localFilter'
import { kindLabels, stateColors, stateLabels, workStatus } from '../materialStatus'

type Material = TransferMaterial & {
  frozen: boolean
  scrap_result_nos: string[]
  scrap_quantity: number
  upstream: string[]; downstream: string[]
  id: number; product_code: string; product_name: string; version: string; edition: string
  department_code: string | null; operation_node_code: string | null
  document_type: keyof typeof kindLabels | null; document_sent: boolean | null
  location_type: string; warehouse_code: string | null; plan_no: string | null
  source_department_code: string | null; target_department_code: string | null
  source_warehouse_code: string | null; target_warehouse_code: string | null
  source_warehouse_name: string | null; target_warehouse_name: string | null
  document_no: string | null; work_status: string | null; quality_status: string; quantity: number; reserved_quantity: number
  available_quantity: number; completed_processes: { process_name: string }[]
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
  return { data: planner ? result.data : result.data.filter(bin => bin.department_code === props.departmentCode) }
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
}, [location, warehouse])
const { rows, loading } = page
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
    plan_nos: row.plan_no ? [row.plan_no] : [], frozen_plan_nos: row.frozen && row.plan_no ? [row.plan_no] : [],
  }
}
const transferring = ref<TransferMaterial>()
function transferSaved() {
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
      <ElButton v-if="location" :loading="loading" @click="page.refresh">刷新</ElButton>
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
      <ElTableColumn v-if="inStock" prop="available_quantity" label="可用" min-width="85" align="right" />
      <ElTableColumn v-if="location === 'operation'" label="已加工" min-width="150">
        <template #default="{ row }">
          <CompletedProcessTags :names="(row as Material).completed_processes.map(p => p.process_name)" />
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" label="状态" min-width="105">
        <template #default="{ row }">
          <ElTag size="small" :type="row.work_status === 'idle' ? 'info' : 'primary'">{{ workStatus[row.work_status] }}</ElTag>
          <ElTag v-if="row.frozen" type="warning" size="small">已冻结</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'document'" label="状态" min-width="100">
        <template #default="{ row }">
          <ElTag size="small" :type="stateColors[row.document_sent ? 'pending' : 'unsent']">
            {{ stateLabels[row.document_sent ? 'pending' : 'unsent'] }}
          </ElTag>
          <ElTag v-if="row.frozen" type="warning" size="small">已冻结</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation' && !planner && auth.hasPermission(['handoff:create', 'handoff:scrap-in'])" label="操作" width="105" fixed="right">
        <template #default="{ row }">
          <ElButton v-if="row.scrap_quantity > 0 && auth.hasPermission('handoff:scrap-in')" link type="primary" :disabled="loading" @click="openScrap(row)">报废入库</ElButton>
          <PlanActionButton v-else-if="row.transfer_quantity > 0 && auth.hasPermission('handoff:create')" :frozen="row.frozen" link :disabled="loading" @click="transferring = row">移料</PlanActionButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
    <PageControls v-if="location" :page="page" />
  </DataTableCard>
  <StockEntryDialog v-if="registering" :bins="bins" :initial-bin="warehouse" @close="registering = false" @saved="stockRegistered" />
  <PurchaseReceiptDialog v-if="purchasing" :initial-bin="warehouse" @close="purchasing = false" @saved="page.refresh()" />
  <QualityInboundDialog v-if="scrapping" :row="scrapping" @close="scrapping = undefined" @saved="page.refresh()" />
  <TransferDialog v-if="transferring" :material="transferring" @close="transferring = undefined" @saved="transferSaved" />
</template>
