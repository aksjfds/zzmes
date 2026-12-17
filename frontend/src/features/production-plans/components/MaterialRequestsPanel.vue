<script setup lang="ts">
import { DetailDialog, FormDialog } from '@/shared/dialog'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { departmentNames } from '@/features/production-departments'
import { operationName } from '@/features/process-designer'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { useCommand } from '@/api/command'
import { readRows, warehouseSources, type RequestTask, type Bin, type MaterialRequest, type MaterialResult, type WarehouseStock, type Source } from '../api/materials'
import { usePage } from '../api/usePage'
import { stateColors, stateLabels } from '../materialStatus'
import PagedTableCard from './PagedTableCard.vue'
import { localFilter } from '@/shared/table/localFilter'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import PageControls from './PageControls.vue'

const props = defineProps<{ processing: boolean }>()
const auth = useAuthStore()
const submit = useCommand()
const pending = ref(false)
const page = usePage((cursor, page_number) => readRows<MaterialRequest>('/material-requests', { before_no: cursor, page_number, pending_only: pending.value }), [pending])
const { rows, loading } = page
const dialog = ref(false)
const busy = ref(false)
const error = ref('')
const request = ref<MaterialRequest>()
const warehouse = ref('')
const keyword = ref('')
const target = ref<RequestTask>()
const task = computed(() => target.value?.id)
const binPage = usePage<Bin>(() => dialog.value && task.value && !request.value
  ? readRows<Bin>('/warehouse-stock/bins')
  : Promise.resolve({ data: [] }), [dialog, task])
const quantities = reactive(new Map<number, number>())
const targets = usePage(cursor => dialog.value && !request.value
  ? readRows<RequestTask>('/material-requests/task-options', { keyword: keyword.value, after_id: cursor })
  : Promise.resolve({ data: [] }), [dialog, keyword])

function taskOperation(row: RequestTask) {
  return operationName(row.operation_node_code) + (row.occurrence > 1 ? '（第' + row.occurrence + '次）' : '')
}

function targetLabel(row: RequestTask) {
  return [taskOperation(row), row.item_name, row.plan_no].join(' · ')
}

function chooseWarehouse(code?: string) {
  warehouse.value = code || ''
  quantities.clear()
  error.value = ''
}

function chooseTarget(row?: RequestTask) {
  if (row?.id !== task.value) chooseWarehouse()
  target.value = row
}

function selectMaterial(id: number, selected: boolean) {
  if (selected) quantities.set(id, 1)
  else quantities.delete(id)
  error.value = ''
}

const sources = ref<{ item: MaterialRequest['items'][number]; choices: (Source & { take: number })[] }[]>([])
const stock = usePage<WarehouseStock>(cursor => task.value && warehouse.value && dialog.value && !request.value
  ? readRows<WarehouseStock>('/material-requests/stock-options', { task_id: task.value, warehouse_code: warehouse.value, after_id: cursor })
  : Promise.resolve({ data: [] }), [task, warehouse, dialog])
const stockRows = stock.rows
watch(stockRows, rows => {
  for (const row of rows) {
    const count = quantities.get(row.stock_in_warehouse_id)
    if (count != null && count > row.available_quantity) {
      quantities.delete(row.stock_in_warehouse_id)
      error.value = '部分物料库存不足，已取消勾选，请重选。'
    }
  }
})
const items = computed(() => [...quantities].filter(([, count]) => count > 0)
  .map(([stock_in_warehouse_id, quantity]) => ({ stock_in_warehouse_id, quantity })))
const ready = computed(() => task.value && warehouse.value && !stock.loading.value && !stock.error.value
  && items.value.length > 0 && items.value.length === quantities.size)

async function open(row?: MaterialRequest) {
  if (busy.value) return
  request.value = row
  error.value = ''
  quantities.clear()
  sources.value = []
  keyword.value = ''
  target.value = undefined
  warehouse.value = row?.warehouse_code ?? ''
  busy.value = true
  try {
    if (row) {
      for (const item of row.items) {
        const choices = await warehouseSources(item.stock_in_warehouse_id)
        sources.value.push({ item, choices: choices.map(choice => ({ ...choice, take: choices.length === 1 ? Math.min(choice.available_quantity, item.quantity) : 0 })) })
      }
    }
    dialog.value = true
  } catch (cause) {
    showActionError(cause, '仓位或来源加载失败')
  } finally { busy.value = false }
}

async function save() {
  if (busy.value) return
  const row = request.value
  if (!row && !ready.value) { error.value = warnInput('请选择任务、仓位和物料，填写数量'); return }
  if (items.value.length > 200 || sources.value.some(line => line.choices.filter(s => s.take > 0).length > 1000)) {
    error.value = warnInput('最多 200 项，每项限 1000 个来源')
    return
  }
  if (row && sources.value.some(line => line.choices.reduce((n, s) => n + (s.take || 0), 0) !== line.item.quantity)) {
    error.value = warnInput('每行分配总数须等于申请数')
    return
  }
  const payload = row ? {
    request_no: row.no, items: sources.value.map(line => ({
      request_item_id: line.item.id, sources: line.choices.filter(s => s.take > 0)
        .map(s => ({ source_ledger_line_id: s.source_ledger_line_id, quantity: s.take })),
    })),
  } : { warehouse_code: warehouse.value, target_task_id: task.value, items: items.value }
  busy.value = true
  try {
    const result = await submit<MaterialResult>('post', row ? '/material-documents/outbound' : '/material-requests', payload)
    ElMessage.success(row ? '已开领料单 ' + result.data.record_no + '，请到「物料交接」发出' : '已提交领料申请 ' + result.data.record_no)
    dialog.value = false
    await page.refresh()
  } catch (cause) {
    error.value = showActionError(cause, '提交失败')
  } finally { busy.value = false }
}
const requestKeyword = ref('')
const selected = ref<MaterialRequest>()
const canIssue = computed(() => auth.hasPermission('material-request:ticket') && auth.hasPermission('stock:view'))
function requestDepartment(row: MaterialRequest) {
  return departmentNames[row.department_code] ?? row.department_code
}
function productLabel(item: MaterialRequest['items'][number]) {
  return `${item.product_name} · ${item.product_code} / ${item.version} / ${item.edition}`
}
const visibleRows = computed(() => localFilter(
  rows.value.map(row => ({
    ...row,
    department: requestDepartment(row),
    stateLabel: row.move_state ? stateLabels[row.move_state] : props.processing ? '待开单' : '待处理',
    stateColor: row.move_state ? stateColors[row.move_state] : 'warning',
    operation: operationName(row.operation_node_code),
    products: [...new Set(row.items.map(productLabel))],
    quantity: row.items.reduce((total, item) => total + item.quantity, 0),
  })),
  requestKeyword.value,
  ['no', 'plan_no', 'operation', 'item_code', 'item_name', 'product_code', 'product_name', 'version', 'edition',
    'move_no', 'department', 'warehouse_name', 'warehouse_code'],
))
</script>
<template>
  <PagedTableCard :page="page" :title="processing ? '领料处理' : '领料申请'" v-model:search="requestKeyword"
    :search-placeholder="processing ? '本页搜单号、部门或物料' : '本页搜单号、工序或物料'">
    <template #actions><ElButton v-if="!processing && auth.hasPermission(['material-request:create']) && auth.hasPermission('material-request:view')" type="primary" :loading="busy" @click="open()">申请领料</ElButton></template>
    <template #filters>
      <ElCheckbox v-model="pending">仅待开单</ElCheckbox>
    </template>
    <ResizableTable :width-key="processing ? 'materials.issues' : 'materials.requests'" :data="visibleRows" v-loading="loading" row-key="no"
      :empty-text="requestKeyword.trim() ? '本页无匹配申请' : pending ? '暂无待开单申请' : '暂无领料申请'">
      <ElTableColumn label="申请单号" min-width="130">
        <template #default="{ row }">
          <ElButton link type="primary" @click="selected = row">{{ row.no }}</ElButton>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="processing" prop="department" label="申请部门" min-width="110" />
      <ElTableColumn prop="operation" label="工序" min-width="90" />
      <ElTableColumn label="产品 / 版本 / 版号" min-width="210" align="center">
        <template #default="{ row }">
          <div v-for="product in row.products" :key="product">{{ product }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155" align="center">
        <template #default="{ row }">
          <div v-for="item in row.items" :key="item.id">{{ item.item_code }} · {{ item.item_name }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="总数（件）" align="right" min-width="110">
        <template #default="{ row }">{{ row.quantity.toLocaleString('zh-CN') }}</template>
      </ElTableColumn>
      <ElTableColumn prop="warehouse_name" label="仓位" min-width="120" />
      <ElTableColumn label="状态" width="100">
        <template #default="{ row }">
          <ElTag :type="row.stateColor" size="small">{{ row.stateLabel }}</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="canIssue" label="操作" fixed="right" width="115">
        <template #default="{ row }">
          <ElButton v-if="!row.move_no" :disabled="busy || loading" link type="primary" @click="open(row)">开单</ElButton>
          <span v-else class="erp-muted">—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <DetailDialog v-if="selected" :title="'领料申请 · ' + selected.no" size="md" @closed="selected = undefined">
    <ElDescriptions :column="2">
      <ElDescriptionsItem label="计划号">{{ selected.plan_no }}</ElDescriptionsItem>
      <ElDescriptionsItem label="申请时间">{{ formatBusinessDateTime(selected.created_at) }}</ElDescriptionsItem>
      <ElDescriptionsItem label="申请部门">{{ requestDepartment(selected) }}</ElDescriptionsItem>
      <ElDescriptionsItem label="工序">{{ operationName(selected.operation_node_code) }}</ElDescriptionsItem>
      <ElDescriptionsItem label="仓位">{{ selected.warehouse_name }}（{{ selected.warehouse_code }}）</ElDescriptionsItem>
      <ElDescriptionsItem label="领料单号">{{ selected.move_no || '—' }}</ElDescriptionsItem>
    </ElDescriptions>
    <ElTable :data="selected.items" row-key="id" max-height="45vh">
      <ElTableColumn label="产品 / 版本 / 版号" min-width="210" align="center">
        <template #default="{ row }">{{ productLabel(row) }}</template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155" align="center">
        <template #default="{ row }">{{ row.item_code }} · {{ row.item_name }}</template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="申请数量（件）" width="135" align="right" />
    </ElTable>
  </DetailDialog>
  <FormDialog v-model="dialog" :title="request ? '创建领料单 · ' + request.no : '申请领料'" size="lg" :busy="busy">
    <ElAlert v-if="error" type="error" :title="error" :closable="false" />
    <ElForm :disabled="busy" label-position="top">
      <template v-if="!request">
        <ElFormItem label="工序任务" required>
          <ElSelect :model-value="target" style="width: 100%" value-key="id" fit-input-width clearable filterable remote
            :remote-method="(text: string) => keyword = text.trim()" :loading="targets.loading.value"
            placeholder="计划号、厂编或物料" @change="chooseTarget">
            <ElOption v-for="row in targets.rows.value" :key="row.id" :value="row" :label="targetLabel(row)" class="task-option">
              <div class="task-heading">
                <ElTag size="small">{{ taskOperation(row) }}</ElTag>
                <strong>{{ row.item_name }}</strong>
                <span class="task-plan">计划 {{ row.plan_no }}</span>
              </div>
              <div class="task-details">
                <span>厂编 {{ row.product_code }}</span>
                <span>物料编码 {{ row.item_code }}</span>
                <span>版本 {{ row.version }} / {{ row.edition }}</span>
                <span v-if="row.due_date">交期 {{ row.due_date }}</span>
              </div>
            </ElOption>
            <template #header><ElButton :loading="targets.loading.value" @click="targets.refresh">刷新</ElButton></template>
            <template #footer><PageControls :page="targets" /></template>
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="来源仓位" required>
          <ElSelect :model-value="warehouse" clearable filterable :disabled="!task" :loading="binPage.loading.value"
            :placeholder="task ? '选择仓位' : '请先选择工序任务'" @change="chooseWarehouse">
            <ElOption v-for="bin in binPage.rows.value" :key="bin.code" :value="bin.code" :label="bin.name + ' · ' + bin.code" />
          </ElSelect>
        </ElFormItem>
        <LoadErrorAlert :message="binPage.error.value" :loading="binPage.loading.value" @retry="binPage.refresh" />
        <PagedTableCard v-if="task && warehouse" embedded :page="stock" title="选择物料">
          <ElTable :data="stockRows" v-loading="stock.loading.value" row-key="stock_in_warehouse_id"
            empty-text="该仓位暂无可领物料">
            <ElTableColumn label="选择" width="64" align="center">
              <template #default="{ row }">
                <ElCheckbox :model-value="quantities.has(row.stock_in_warehouse_id)" :aria-label="'选择' + row.item_name"
                  :disabled="!row.available_quantity"
                  @change="selectMaterial(row.stock_in_warehouse_id, !!$event)" />
              </template>
            </ElTableColumn>
            <ElTableColumn label="物料" min-width="160">
              <template #default="{ row }">{{ row.item_name }} · {{ row.item_code }}</template>
            </ElTableColumn>
            <ElTableColumn prop="available_quantity" label="可用" width="95" />
            <ElTableColumn label="申请数" width="170"><template #default="{ row }">
              <ElInputNumber v-if="quantities.has(row.stock_in_warehouse_id)" :model-value="quantities.get(row.stock_in_warehouse_id)"
                :min="1" :max="row.available_quantity" :precision="0" style="width: 100%"
                @update:model-value="quantities.set(row.stock_in_warehouse_id, $event ?? 0)" />
              <span v-else class="erp-muted">—</span>
            </template></ElTableColumn>
          </ElTable>
        </PagedTableCard>
        <ElText v-if="task && warehouse" type="info">已选 {{ quantities.size }} 项，申请不占库存</ElText>
      </template>
      <p v-if="processing && request">
        {{ requestDepartment(request) }} · {{ request.plan_no }} · {{ operationName(request.operation_node_code) }} · {{ request.warehouse_name }}
      </p>
      <section v-for="line in sources" :key="line.item.id">
        <h3>物料 <template v-if="processing">{{ line.item.item_name }} · </template>{{ line.item.item_code }} · 申请 {{ line.item.quantity }}</h3>
        <p v-if="!line.choices.length">无可用来源</p>
        <ElFormItem v-for="source in line.choices" :key="source.source_ledger_line_id" :label="'入仓 ' + formatBusinessDateTime(source.received_at) + ' · 可用 ' + source.available_quantity">
          <ElInputNumber v-model="source.take" :min="0" :max="source.available_quantity" :precision="0" />
        </ElFormItem>
      </section>
    </ElForm>
    <template #footer><ElButton type="primary" :loading="busy" :disabled="!request && !ready" @click="save">{{ request ? '确认开单' : '提交申请' }}</ElButton></template>
  </FormDialog>
</template>

<style scoped>
.task-option.el-select-dropdown__item {
  height: auto;
  padding-block: 9px;
  line-height: 1.5;
  white-space: normal;
  overflow-wrap: anywhere;
}
.task-heading, .task-details { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; }
.task-plan { margin-left: auto; }
.task-details { margin-top: 4px; color: var(--erp-text-secondary); font-size: 13px; font-weight: 400; }
</style>
