<script setup lang="ts">
import { DetailDialog, useDialogRequest } from '@/shared/dialog'
import { formatTimeCell } from '@/shared/format/dateTime'
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { operationName } from '@/features/process-designer'
import { departmentNames } from '@/features/production-departments'
import { readRows, type Bin, type Source, type TransferMaterial, type WarehouseStock } from '../api/materials'
import { usePage } from '../api/usePage'
import TransferDialog from '../execution/TransferDialog.vue'
import PagedTableCard from './PagedTableCard.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { localFilter } from '@/shared/table/localFilter'
import { kindLabels, qualityStatus, stateColors, stateLabels, workStatus } from '../materialStatus'

type Material = TransferMaterial & {
  id: number; product_code: string; version: string; edition: string
  department_code: string | null; operation_node_code: string | null
  document_type: keyof typeof kindLabels | null; document_sent: boolean | null
  location_type: string; warehouse_code: string | null; plan_no: string | null
  source_department_code: string | null; target_department_code: string | null
  source_warehouse_code: string | null; target_warehouse_code: string | null
  document_no: string | null; work_status: string | null; quality_status: string; quantity: number; reserved_quantity: number
  available_quantity: number; completed_processes: { process_name: string }[]
}
type MaterialSummary = Pick<Material, 'id' | 'item_code' | 'item_name' | 'product_code' | 'version' | 'edition' | 'quantity'>
const props = defineProps<{ departmentCode: string }>()
const isWarehouse = props.departmentCode === 'warehouse'
const auth = useAuthStore()
const planner = auth.user?.role === 'planner'
const locations = [
  { key: 'operation', label: '工序内', allowed: !isWarehouse && auth.hasPermission(planner ? 'stock:view' : 'material:view') },
  { key: 'warehouse', label: '在仓', allowed: auth.hasPermission('stock:view') },
  { key: 'document', label: '在单物料', allowed: !isWarehouse && auth.hasPermission(planner ? 'stock:view' : 'handoff:view') },
  { key: 'summary', label: '全厂总量', allowed: planner && auth.hasPermission('stock:view') },
].filter(item => item.allowed)
const location = ref(locations[0]?.key)
const searchPlaceholder = computed(() => {
  if (location.value === 'operation') return '本页搜计划号、厂编或物料'
  if (location.value === 'document') return '本页搜单号、厂编或物料'
  if (location.value === 'warehouse') return '本页搜厂编、物料或仓位'
  return '本页搜厂编或物料'
})
const warehouse = ref('')
const stockId = ref<number>()
const summary = computed(() => location.value === 'summary')
const inStock = computed(() => isWarehouse && location.value === 'warehouse')
const binPage = usePage<Bin>(async () => {
  if (!isWarehouse || !auth.hasPermission('stock:view')) return { data: [] }
  const result = await readRows<Bin>('/warehouse-stock/bins')
  return { data: result.data.filter(bin => bin.department_code === props.departmentCode) }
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
  if (!location.value) return { data: [] }
  return readRows<Material>('/materials/current', {
    cursor, page_number, location_type: location.value,
    warehouse_code: location.value === 'warehouse' ? warehouse.value.trim() || undefined : undefined,
  })
}, [location, warehouse])
const { rows, loading } = page
const transferring = ref<TransferMaterial>()
function transferSaved() {
  transferring.value = undefined
  void page.refresh()
}
const startSources = useDialogRequest()
const sources = usePage(async cursor => {
  const signal = startSources()
  if (!stockId.value) return { data: [] }
  return readRows<Source>('/warehouse-stock/sources', { stock_in_warehouse_id: stockId.value, after_id: cursor, limit: 50 }, signal)
}, [stockId])
const sourceRows = sources.rows
const keyword = ref('')
watch(location, () => {
  stockId.value = undefined
  keyword.value = ''
})
const visibleRows = computed(() => localFilter(rows.value, keyword.value, [
  'plan_no', 'product_code', 'item_code', 'item_name', 'document_no', 'warehouse_name', 'warehouse_code',
]))
</script>
<template>
  <PagedTableCard :page="page" :title="isWarehouse ? '库存' : props.departmentCode === 'machining' ? '物料' : '物料与库存'" v-model:search="keyword" :search-placeholder="searchPlaceholder">
    <template #filters>
      <ElRadioGroup v-if="locations.length > 1" v-model="location"><ElRadioButton v-for="item in locations" :key="item.key" :value="item.key">{{ item.label }}</ElRadioButton></ElRadioGroup>
      <ElFormItem v-if="inStock">
        <ElSelect v-model="warehouse" :loading="binsLoading" clearable filterable placeholder="全部仓位">
          <ElOption v-for="bin in bins" :key="bin.code" :value="bin.code" :label="bin.name + ' · ' + bin.code" />
        </ElSelect>
      </ElFormItem>
      <ElInput v-else-if="location === 'warehouse'" v-model="warehouse" clearable placeholder="仓位编号" />
    </template>
    <LoadErrorAlert v-if="inStock" title="仓位筛选加载失败" :message="binsError" :loading="binsLoading" @retry="binPage.refresh" />
    <ElTable :data="visibleRows" v-loading="loading" row-key="id" empty-text="无匹配物料">
      <ElTableColumn v-if="inStock" label="仓位" min-width="145">
        <template #default="{ row }">
          <strong>{{ row.warehouse_name }}</strong>
          <div class="erp-muted">{{ row.warehouse_code }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" prop="plan_no" label="计划号" min-width="145" />
      <ElTableColumn v-if="location === 'document'" label="单据" min-width="145">
        <template #default="{ row }">
          {{ kindLabels[row.document_type as keyof typeof kindLabels] }}单
          <div class="erp-muted">{{ row.document_no }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="厂编 / 版本 / 版号" min-width="175">
        <template #default="{ row }">{{ row.product_code }} / {{ row.version }} / {{ row.edition }}</template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155">
        <template #default="{ row }">{{ row.item_code }} · {{ row.item_name }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="planner && location === 'operation'" label="部门" min-width="110">
        <template #default="{ row }">{{ departmentNames[row.department_code] }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" label="工序" min-width="95">
        <template #default="{ row }">{{ operationName(row.operation_node_code) }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'warehouse' && !inStock" prop="warehouse_code" label="仓位" min-width="125" />
      <ElTableColumn v-if="location === 'document'" label="流向" min-width="190">
        <template #default="{ row }">
          {{ row.source_warehouse_code || departmentNames[row.source_department_code] }}
          → {{ row.target_warehouse_code || departmentNames[row.target_department_code] }}
        </template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="数量" min-width="85" align="right" />
      <ElTableColumn v-if="inStock" prop="available_quantity" label="可用" min-width="85" align="right" />
      <ElTableColumn v-if="location === 'operation' || (location === 'warehouse' && !inStock)" label="已加工" min-width="125">
        <template #default="{ row }">{{ (row as Material).completed_processes.map(p => p.process_name).join('、') || '—' }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'operation'" label="状态" min-width="105">
        <template #default="{ row }">
          <ElTag :type="row.work_status === 'idle' ? 'info' : 'primary'">{{ workStatus[row.work_status] }}</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'document'" label="状态" min-width="100">
        <template #default="{ row }">
          <ElTag :type="stateColors[row.document_sent ? 'pending' : 'unsent']">
            {{ stateLabels[row.document_sent ? 'pending' : 'unsent'] }}
          </ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'warehouse' && !inStock" label="质量" min-width="95">
        <template #default="{ row }">{{ qualityStatus[row.quality_status] }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="location === 'warehouse' && !isWarehouse && !planner" label="来源"><template #default="{ row }"><ElButton link type="primary" @click="stockId = row.id">查看</ElButton></template></ElTableColumn>
      <ElTableColumn v-if="location === 'operation' && !planner && auth.hasPermission('handoff:create')" label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <ElButton v-if="row.transfer_batches.length" link type="primary" :disabled="loading" @click="transferring = row">移料</ElButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ElTable>
  </PagedTableCard>
  <TransferDialog v-if="transferring" :material="transferring" @close="transferring = undefined" @saved="transferSaved" />
  <DetailDialog :model-value="!!stockId" title="库存明细" @closed="stockId = undefined" size="lg">
    <PagedTableCard embedded :page="sources" title="库存来源">
      <ElTable :data="sourceRows" row-key="source_ledger_line_id">
        <ElTableColumn prop="received_at" label="入仓时间" :formatter="formatTimeCell" min-width="165" />
        <ElTableColumn prop="quantity" label="剩余" />
        <ElTableColumn prop="reserved_quantity" label="在单" />
        <ElTableColumn prop="available_quantity" label="可用" />
      </ElTable>
    </PagedTableCard>
  </DetailDialog>
</template>
