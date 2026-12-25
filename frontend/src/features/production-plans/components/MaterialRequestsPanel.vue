<script setup lang="ts">
import type { PracticeApi } from '@/api/practice'
import type { RequestProgress } from '../practice/request'
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import PlanActionButton from './PlanActionButton.vue'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import ProductCell from './ProductCell.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import { useConfirm, DialogQuantity, DialogTable, DialogFieldGrid, DialogSection, DialogSummary, DetailDialog, ComplexFormDialog } from '@/shared/dialog'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { departmentNames } from '@/features/production-departments'
import { operationName } from '@/features/process-designer'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { computed, reactive, ref, watch, watchEffect } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { useCommand } from '@/api/command'
import { readDialogRows, readRows, type RequestTask, type Bin, type MaterialRequest, type MaterialResult, type WarehouseStock } from '../api/materials'
import { handoffPreview } from '../handoffPreview'
import { usePage } from '../api/usePage'
import { stateColors, stateLabels } from '../materialStatus'
import PagedTableCard from './PagedTableCard.vue'
import { localFilter } from '@/shared/table/localFilter'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import PageControls from './PageControls.vue'

const props = defineProps<{ processing: boolean; practice?: PracticeApi; practiceReady?: boolean; practiceDone?: boolean }>()
const emit = defineEmits<{ progress: [RequestProgress]; completed: [] }>()
const practice = props.practice
const source = { localOnly: !!practice }
const read = practice ? practice.read : readRows
const lookup = practice ? practice.read : readDialogRows
const auth = useAuthStore()
const submit = practice ? practice.submit : useCommand()
const stamp = auth.user?.department_code === 'stamp'
const canView = auth.hasPermission('material-request:view')
const canIssue = auth.hasPermission('material-request:ticket')
const canCreate = !props.processing && auth.hasPermission('material-request:create')
const canCancel = canCreate && canView && auth.hasPermission('ledger:view') && auth.hasPermission(['ledger:reverse', 'ledger:reverse-others'])
const confirmAction = useConfirm()
const pending = ref(!canView)
const page = usePage((cursor, page_number) => canView || canIssue
  ? read<MaterialRequest>('/material-requests', { before_no: cursor, page_number, pending_only: pending.value })
  : Promise.resolve({ data: [] }), [pending], 50, 'requests', source)
const { rows, loading } = page
const dialog = ref(false)
const busy = ref(false)
const error = ref('')
const request = ref<MaterialRequest>()
const issueQuantities = ref<Record<number, number | undefined>>({})
const warehouse = ref('')
const keyword = ref('')
const target = ref<RequestTask>()
const task = computed(() => target.value?.id)
const binPage = usePage<Bin>(() => dialog.value && task.value && !request.value
  ? read<Bin>('/warehouse-stock/bins')
  : Promise.resolve({ data: [] }), [dialog, task], 50, undefined, source)
type RequestStock = WarehouseStock & { request_remaining: number }
const quantities = reactive(new Map<number, { stock: RequestStock; quantity?: number }>())
const targets = usePage(cursor => dialog.value && !request.value
  ? lookup<RequestTask>('/material-requests/task-options', { keyword: keyword.value, after_id: cursor })
  : Promise.resolve({ data: [] }), [dialog, keyword], 50, undefined, source)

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
  if (row?.id !== task.value) chooseWarehouse(stamp && row ? 'WH-03' : undefined)
  target.value = row
}

function requestLimit(row: RequestStock) {
  return Math.min(row.quantity, row.request_remaining)
}

function selectMaterial(row: RequestStock, selected: boolean) {
  if (selected) quantities.set(row.stock_in_warehouse_id, { stock: row, quantity: 1 })
  else quantities.delete(row.stock_in_warehouse_id)
  error.value = ''
}

function changeQuantity(id: number, value?: number) {
  const line = quantities.get(id)
  if (line) line.quantity = value
  error.value = ''
}

const stock = usePage<RequestStock>(cursor => task.value && warehouse.value && dialog.value && !request.value
  ? lookup<RequestStock>('/material-requests/stock-options', { task_id: task.value, warehouse_code: warehouse.value, after_id: cursor })
  : Promise.resolve({ data: [] }), [task, warehouse, dialog], 50, undefined, source)
const stockRows = computed(() => stamp ? stock.rows.value.filter(row => row.freeze_task_id === task.value) : stock.rows.value)
const hasReturns = computed(() => stockRows.value.some(row => row.freeze_task_id != null))
watch(stockRows, rows => {
  for (const row of rows) {
    const line = quantities.get(row.stock_in_warehouse_id)
    if (line) line.stock = row
  }
})
const quantityError = computed(() => {
  const totals = new Map<string, number>()
  for (const { stock, quantity } of quantities.values()) {
    const issue = quantityIssue('申请数', quantity, 1, stock.quantity)
    if (issue) return `${stock.item_code} · ${stock.item_name}，${issue}`
    if (stock.freeze_task_id != null) {
      if ((quantity ?? 0) > stock.request_remaining) return stock.item_name + '还可领回 ' + stock.request_remaining + ' 件'
      continue
    }
    const total = (totals.get(stock.item_code) ?? 0) + (quantity ?? 0)
    if (total > stock.request_remaining) return `${stock.item_name}超出工序任务领料上限，还可申请 ${stock.request_remaining} 件`
    totals.set(stock.item_code, total)
  }
  return ''
})
const ready = computed(() => task.value && warehouse.value && !stock.loading.value && !stock.error.value
  && quantities.size > 0 && !quantityError.value)

if (practice) watchEffect(() => {
  emit('progress', {
    open: dialog.value, task: task.value, warehouse: warehouse.value, selected: quantities.size === 1,
    quantity: quantities.values().next().value?.quantity,
  })
})

function open(row?: MaterialRequest) {
  if (busy.value) return
  request.value = row
  issueQuantities.value = Object.fromEntries((row?.items ?? []).map(item => [item.id, item.quantity]))
  error.value = ''
  quantities.clear()
  keyword.value = ''
  target.value = undefined
  warehouse.value = row?.warehouse_code ?? ''
  dialog.value = true
}

async function cancelRequest(row: MaterialRequest) {
  const ledger_no = row.cancel_ledger_no
  if (!canCancel || !ledger_no || busy.value) return
  busy.value = true
  try {
    const accepted = await confirmAction({
      title: '取消领料申请', message: `确定取消领料申请 ${row.no}？`,
      description: '取消后将恢复可申请数量。', type: 'danger', cancelText: '返回', confirmText: '确认取消',
      submit: () => submit('post', '/operations/reversal', { reason: '取消领料申请' }, { ledger_no }),
      successMessage: '已取消领料申请',
    })
    if (accepted) await page.refresh()
  } finally {
    busy.value = false
  }
}

function validIssue(row: MaterialRequest) {
  error.value = ''
  for (const item of row.items) {
    const issue = quantityIssue('发料数', issueQuantities.value[item.id], 1, item.quantity)
    if (issue) {
      error.value = warnInput(row.items.length > 1 ? item.item_code + '：' + issue : issue)
      return false
    }
  }
  return true
}

function preview() {
  const row = request.value
  if (!row || !canIssue || !row.can_issue || row.frozen || !validIssue(row)) return false
  return handoffPreview('requisition', row.items.map(item => ({
    ...item, quantity: issueQuantities.value[item.id]!, plan_no: row.plan_no, source: row.warehouse_name,
    destination: requestDepartment(row) + ' · ' + operationName(row.operation_node_code),
  })), [['领料申请单', row.no]])
}

async function save() {
  if (practice && !props.practiceReady) return
  if (busy.value) return
  const row = request.value
  if (row && (!canIssue || !row.can_issue || row.frozen || !validIssue(row))) return
  if (!row && !ready.value) {
    error.value = warnInput(!task.value ? '请选择工序任务' : !warehouse.value ? '请选择仓位'
      : stock.loading.value ? '库存正在加载，请稍候' : stock.error.value || quantityError.value || '请选择物料')
    return
  }
  if (quantities.size > 200) {
    error.value = warnInput('每次最多申请 200 条物料明细')
    return
  }
  const items = Array.from(quantities, ([stock_in_warehouse_id, line]) => ({ stock_in_warehouse_id, quantity: line.quantity }))
  const payload = row ? {
    request_no: row.no,
    items: row.items.map(item => ({ request_item_id: item.id, quantity: issueQuantities.value[item.id] })),
  } : { warehouse_code: warehouse.value, target_task_id: task.value, items }
  busy.value = true
  try {
    const result = await submit<MaterialResult>('post', row ? '/material-documents/outbound' : '/material-requests', payload)
    if (practice) {
      dialog.value = false
      await page.goTo(1)
      emit('completed')
      return
    }
    ElMessage.success(row ? '发料单 ' + result.data.record_no + ' 已发出' : '已提交领料申请 ' + result.data.record_no)
    dialog.value = false
    await page.refresh()
  } catch (cause) {
    error.value = showActionError(cause, row ? '发料失败' : '领料申请提交失败')
  } finally { busy.value = false }
}
const requestKeyword = ref('')
const selected = ref<MaterialRequest>()
function requestDepartment(row: MaterialRequest) {
  return departmentNames[row.department_code] ?? row.department_code
}
const visibleRows = computed(() => localFilter(
  rows.value.map(row => ({
    ...row,
    department: requestDepartment(row),
    stateLabel: row.move_state ? stateLabels[row.move_state] : props.processing ? '待开单' : '待处理',
    stateColor: row.move_state ? stateColors[row.move_state] : 'warning',
    operation: operationName(row.operation_node_code),
    productCount: new Set(row.items.map(item => JSON.stringify([item.product_code, item.version, item.edition]))).size,
    issued: row.move_no ? row.items.reduce((sum, item) => sum + BigInt(item.issued_quantity ?? item.quantity), 0n) : null,
    quantity: row.items.reduce((total, item) => total + BigInt(item.quantity), 0n),
  })),
  requestKeyword.value,
  ['no', 'plan_no', 'operation', 'item_code', 'item_name', 'product_code', 'product_name', 'version', 'edition',
    'move_no', 'department', 'warehouse_name', 'warehouse_code'],
))
</script>
<template>
  <DataTableCard v-if="!canView && !canIssue && canCreate">
    <template #title>领料申请</template>
    <template #actions><ElButton type="primary" :loading="busy" :data-practice="practice && 'create'" :disabled="practiceDone" @click="open()">申请领料</ElButton></template>
  </DataTableCard>
  <PagedTableCard v-else-if="canView || canIssue" :page="page" :title="processing ? '领料处理' : '领料申请'" v-model:search="requestKeyword"
    :search-placeholder="processing ? '本页搜单号、部门或物料' : '本页搜单号、工序或物料'">
    <template #actions><ElButton v-if="canCreate" type="primary" :loading="busy" :data-practice="practice && 'create'" :disabled="practiceDone" @click="open()">申请领料</ElButton></template>
    <template #filters>
      <ElSelect v-if="canView" v-model="pending" aria-label="开单状态">
        <ElOption :value="false" label="全部状态" />
        <ElOption :value="true" label="待开单" />
      </ElSelect>
    </template>
    <ResizableTable :width-key="practice ? 'practice.requests' : processing ? 'materials.issues' : 'materials.requests'" :data="visibleRows" v-loading="loading" row-key="no"
      :empty-text="requestKeyword.trim() ? '本页无匹配申请' : pending ? '暂无待开单申请' : '暂无领料申请'">
      <ElTableColumn label="申请单号" min-width="130">
        <template #default="{ row }">
          <ElButton link type="primary" @click="selected = row">{{ row.no }}</ElButton>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="plan_no" label="计划号" min-width="150" class-name="data-reference">
        <template #default="{ row }">{{ row.plan_no }} <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag></template>
      </ElTableColumn>
      <ElTableColumn v-if="processing" prop="department" label="申请部门" min-width="110" />
      <ElTableColumn prop="operation" label="工序" min-width="90" />
      <ElTableColumn label="厂编" min-width="210" align="center">
        <template #default="{ row }">
          <ProductCell v-if="row.productCount === 1" :product="row.items[0]" />
          <span v-else>{{ row.productCount }} 个产品版本</span>
        </template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155" align="center">
        <template #default="{ row }">
          <TableIdentity v-if="row.items.length === 1" :primary="row.items[0].item_name" :secondary="row.items[0].item_code" />
          <ElButton v-else link type="primary" @click="selected = row">{{ row.items.length }} 项明细</ElButton>
        </template>
      </ElTableColumn>
      <ElTableColumn label="申请数" class-name="data-metric" align="right" min-width="110">
        <template #default="{ row }">{{ row.quantity.toLocaleString('zh-CN') }}</template>
      </ElTableColumn>
      <ElTableColumn label="发料数" class-name="data-metric" align="right" min-width="100">
        <template #default="{ row }">{{ row.issued?.toLocaleString('zh-CN') ?? '—' }}</template>
      </ElTableColumn>
      <ElTableColumn prop="warehouse_name" label="仓位" min-width="120" />
      <ElTableColumn label="申请时间" width="165">
        <template #default="{ row }">{{ formatBusinessDateTime(row.created_at) }}</template>
      </ElTableColumn>
      <ElTableColumn label="状态" width="100">
        <template #default="{ row }">
          <ElTag :type="row.stateColor" size="small">{{ row.stateLabel }}</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="canIssue || canCancel" label="操作" fixed="right" width="115" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <PlanActionButton v-if="canIssue && row.can_issue" :frozen="row.frozen" :disabled="busy || loading" link @click="open(row)">开单</PlanActionButton>
          <ElButton v-else-if="canCancel && row.cancel_ledger_no" link type="danger"
            :disabled="busy || loading" @click="cancelRequest(row)">取消</ElButton>
          <span v-else class="erp-muted">—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <DetailDialog v-if="selected" :title="'领料申请 · ' + selected.no" size="md" @closed="selected = undefined">
    <DialogSummary :items="{
      计划号: selected.plan_no, 申请时间: formatBusinessDateTime(selected.created_at),
      申请部门: requestDepartment(selected), 工序: operationName(selected.operation_node_code),
      仓位: selected.warehouse_name + '（' + selected.warehouse_code + '）', 发料单号: selected.move_no || '—',
    }" />
    <DialogTable title="申请明细" :rows="selected.items" row-key="id">
      <ElTableColumn label="厂编" min-width="210" align="center">
        <template #default="{ row }"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155" align="center">
        <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="申请数" width="100" align="right" />
      <ElTableColumn v-if="selected.move_no" prop="issued_quantity" label="发料数" width="100" align="right" />
    </DialogTable>
  </DetailDialog>
  <ComplexFormDialog v-model="dialog" :preview="request ? preview : undefined" :title="request ? '创建发料单 · ' + request.no : '申请领料'" size="lg" :busy="busy">
    <ElAlert v-if="error" type="error" :title="error" :closable="false" />
    <ElForm :disabled="busy" label-position="top">
      <template v-if="!request">
        <DialogSection title="领料信息">
          <DialogFieldGrid>
            <ElFormItem label="工序任务" required>
              <ElSelect :data-practice="practice && 'task'" :model-value="target" style="width: 100%" value-key="id" fit-input-width clearable filterable remote
                :remote-method="(text: string) => keyword = text.trim()" :loading="targets.loading.value"
                placeholder="计划号、厂编或物料" @change="chooseTarget">
                <ElOption v-for="row in targets.rows.value" :key="row.id" :value="row" :disabled="row.frozen" :label="targetLabel(row)" class="task-option">
                  <div class="task-heading">
                    <ElTag size="small">{{ taskOperation(row) }}</ElTag>
                    <strong>{{ row.item_name }}</strong>
                    <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag>
                    <span class="task-plan">计划 {{ row.plan_no }}</span>
                  </div>
                  <div class="task-details">
                    <span>厂编 {{ formatFactoryCode(row) }}</span>
                    <span>物料编码 {{ row.item_code }}</span>
                    <span v-if="row.due_date">交期 {{ row.due_date }}</span>
                  </div>
                </ElOption>
                <template #header><RefreshButton :loading="targets.loading.value" @refresh="targets.refresh" /></template>
                <template #footer><PageControls :page="targets" /></template>
              </ElSelect>
            </ElFormItem>
            <ElFormItem label="来源仓位" required>
              <ElSelect :data-practice="practice && 'bin'" :model-value="warehouse" clearable filterable :disabled="!task || stamp" :loading="binPage.loading.value"
                :placeholder="task ? '选择仓位' : '请先选择工序任务'" @change="chooseWarehouse">
                <ElOption v-for="bin in binPage.rows.value" :key="bin.code" :value="bin.code" :label="bin.name + ' · ' + bin.code" />
              </ElSelect>
            </ElFormItem>
          </DialogFieldGrid>
          <LoadErrorAlert :message="binPage.error.value" :loading="binPage.loading.value" @retry="binPage.refresh" />
        </DialogSection>
        <PagedTableCard v-if="task && warehouse" embedded :page="stock" title="选择物料">
          <ElTable :data="stockRows" v-loading="stock.loading.value" row-key="stock_in_warehouse_id"
            empty-text="该仓位暂无可领物料">
            <ElTableColumn label="选择" width="64" align="center">
              <template #default="{ row }">
                <ElCheckbox :data-practice="practice && 'item'" :model-value="quantities.has(row.stock_in_warehouse_id)" :aria-label="'选择' + row.item_name"
                  :disabled="requestLimit(row) <= 0 && !quantities.has(row.stock_in_warehouse_id)"
                  @change="selectMaterial(row, !!$event)" />
              </template>
            </ElTableColumn>
            <ElTableColumn label="物料" min-width="160">
              <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
            </ElTableColumn>
            <ElTableColumn v-if="hasReturns" label="加工进度" min-width="150">
              <template #default="{ row }">
                <TableIdentity v-if="row.freeze_task_id != null" primary="冻结转仓"
                  :secondary="[...row.completed_operation_names, ...row.completed_process_names].join('、') || '未加工'" />
                <span v-else>—</span>
              </template>
            </ElTableColumn>
            <ElTableColumn prop="quantity" label="库存" width="95" />
            <ElTableColumn label="可申请" width="95">
              <template #default="{ row }">{{ requestLimit(row) }}</template>
            </ElTableColumn>
            <ElTableColumn label="申请数" width="170"><template #default="{ row }">
              <DialogQuantity :data-practice="practice && 'quantity'" v-if="quantities.has(row.stock_in_warehouse_id)" label="申请数" :model-value="quantities.get(row.stock_in_warehouse_id)?.quantity"
                :min="1" :max="requestLimit(row)" style="width: 100%"
                @update:model-value="changeQuantity(row.stock_in_warehouse_id, $event)" />
              <span v-else class="erp-muted">—</span>
            </template></ElTableColumn>
          </ElTable>
        </PagedTableCard>
        <ElText v-if="quantityError" type="danger" role="alert">{{ quantityError }}</ElText>
        <ElText v-else-if="task && warehouse" type="info">已选 {{ quantities.size }} 项，申请不占库存</ElText>
      </template>
      <DialogSummary v-if="processing && request" :items="{
        申请部门: requestDepartment(request), 计划号: request.plan_no,
        工序: operationName(request.operation_node_code), 仓位: request.warehouse_name,
      }" />
      <DialogTable v-if="request" :rows="request.items" title="领料明细" row-key="id">
        <ElTableColumn label="厂编" min-width="180">
          <template #default="{ row }"><ProductCell :product="row" /></template>
        </ElTableColumn>
        <ElTableColumn label="物料" min-width="150">
          <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
        </ElTableColumn>
        <ElTableColumn prop="quantity" label="申请数" width="100" align="right" />
        <ElTableColumn label="发料数" width="170">
          <template #default="{ row }">
            <DialogQuantity v-model="issueQuantities[row.id]" label="发料数" :max="row.quantity" @update:model-value="error = ''" />
          </template>
        </ElTableColumn>
      </DialogTable>
    </ElForm>
    <template #footer><ElButton type="primary" :loading="busy" :data-practice="practice && 'submit'" :disabled="(!request && !ready) || (!!practice && !practiceReady)" @click="save">{{ request ? '确认发出' : '提交申请' }}</ElButton></template>
  </ComplexFormDialog>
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
