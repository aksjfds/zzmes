<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { DialogFieldGrid, DialogQuantity, DialogTable, OperationDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { computed, onMounted, ref } from 'vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { PROCESS_ROUTE } from '@/permission/constants'
import { useAuthStore } from '@/stores/auth'
import { queryWorkshopRecords } from '@/features/workshop-catalog'
import { errorText, readDialog, useWorkshopAction, type DispatchMaterial, type ProcessSetOptions, type Sources, type Task } from './workshop'
import StaffChoice from './StaffChoice.vue'

const props = defineProps<{
  task?: Pick<Task, 'id' | 'operation_node_code' | 'item_name'>
  resultNo?: string
  repairProcess?: string
  repairWorkshop?: string | null
  material?: DispatchMaterial
}>()
const emit = defineEmits<{ close: []; saved: [] }>()
const taskId = computed(() => props.material?.task_id ?? props.task?.id)
const node = computed(() => props.material?.operation_node_code ?? props.task?.operation_node_code)
const mainRepair = !!props.resultNo && !!props.material
const processRepair = !!props.resultNo && !mainRepair
const title = computed(() => props.resultNo
  ? '返修派工'
  : '生产派工')
const { error, saving, save } = useWorkshopAction()
const loading = ref(false)
const loadError = ref('')
const auth = useAuthStore()
const processSets = ref<ProcessSetOptions>()
const needsSet = computed(() => processSets.value?.requires_process_set && processSets.value.process_set_id === null)
const nextStep = computed(() => processSets.value?.data.find(route => route.id === processSets.value?.process_set_id)
  ?.members.find(step => step.process_code === props.material?.remaining_processes[0]))
const process = ref('')
const worker = ref('')
const workshop = ref(props.repairWorkshop ?? undefined)
const outsource = computed(() => node.value === 'OP-OUTSOURCE')
const sharedGroup = ref<string>()
const workerReady = computed(() => outsource.value ? processRepair || !!process.value
  : !!workshop.value || (node.value === 'OP-ASSEMBLY' && sharedGroup.value === 'G-ASSEMBLY'))
const quantity = ref<number>()
type RepairSources = Sources & {
  original_worker_code: string | null
  original_worker_name: string | null
  original_process_name: string | null
  original_process_group_code: string | null
  replacement_options: {
    stock_id: number; item_code: string; item_name: string; available_quantity: number; unit_usage: number
  }[]
}
const materials = ref<Sources | RepairSources>()
const repairSource = computed(() => materials.value && 'original_worker_name' in materials.value ? materials.value : undefined)
const quantities = ref<Record<number, number>>({})
const assembly = computed(() => {
  const page = materials.value
  if (props.resultNo || !page?.converts_components) return
  const parts = props.material?.components ?? []
  const stock = new Map<string, number>()
  for (const row of page.data) {
    stock.set(row.item_code, (stock.get(row.item_code) ?? 0) + row.quantity)
  }
  const count = quantity.value
  const rows = parts.map(part => ({
    ...part, available: stock.get(part.item_code) ?? 0,
    required: count && Number.isSafeInteger(count) && count > 0 ? part.unit_usage * count : undefined,
  }))
  const valid = rows.length > 0 && rows.every(part => Number.isSafeInteger(part.unit_usage) && part.unit_usage > 0)
  const limit = valid ? rows.reduce((max, part) => Math.min(max, Math.floor(part.available / part.unit_usage)),
    props.material?.dispatchable_quantity ?? 0) : 0
  return { rows, valid, limit }
})

// 按接口返回的库存顺序分摊，同一种配件的需求只计算一次。
const inputs = computed(() => {
  const rows = materials.value?.data ?? []
  if (!assembly.value) return rows.map(row => ({
    stock_in_operation_id: row.stock_in_operation_id,
    quantity: quantities.value[row.stock_in_operation_id] ?? 0,
  })).filter(item => item.quantity > 0)
  if (quantityError.value || !quantity.value) return []
  const remaining = new Map(assembly.value.rows.map(part => [part.item_code, part.required ?? 0]))
  const allocated = []
  for (const row of rows) {
    const need = remaining.get(row.item_code) ?? 0
    const assigned = Math.min(need, row.quantity)
    if (assigned <= 0) continue
    allocated.push({ stock_in_operation_id: row.stock_in_operation_id, quantity: assigned })
    remaining.set(row.item_code, need - assigned)
  }
  return allocated
})
const repairAvailable = computed(() => materials.value?.data.reduce((sum, row) => sum + row.quantity, 0) ?? 0)
const replacements = ref<Record<number, number>>({})
const parts = computed(() => (repairSource.value?.replacement_options ?? []).map(part => ({
  ...part, limit: Math.min(part.available_quantity, part.unit_usage * repairAvailable.value),
})))
const extraItems = computed(() => parts.value.flatMap(({ stock_id }) => {
  const count = replacements.value[stock_id] ?? 0
  return count > 0 ? [{ stock_id, quantity: count }] : []
}))
const summary = computed(() => {
  const row = props.material
  const info: Record<string, string | undefined> = row ? {
    物料: row.item_name + ' · ' + row.item_code, 计划号: row.plan_no, 厂编: formatFactoryCode(row),
  } : { 物料: props.task?.item_name }
  if (outsource.value && !processRepair) info.工艺 = materials.value?.outsource_process?.name
  if (!props.resultNo) {
    if (nextStep.value && node.value !== 'OP-ASSEMBLY') {
      info.加工工艺 = nextStep.value.process_name
      info.单价 = String(nextStep.value.unit_price)
    }
    if (row) info.可派工 = (assembly.value?.limit ?? singleSource.value?.quantity ?? row.dispatchable_quantity) + (row.components?.length ? ' 套' : ' 件')
    return info
  }
  const source = repairSource.value
  if (processRepair || source?.original_worker_name || source?.original_process_name) {
    info[outsource.value ? '原加工商' : '原加工工人'] = source?.original_worker_name ?? undefined
    info.加工工艺 = source?.original_process_name ?? props.repairProcess
  }
  info.返修数量 = source ? repairAvailable.value + ' 件' : undefined
  return info
})
const total = computed(() => props.resultNo
  ? repairAvailable.value
  : inputs.value.reduce((sum, item) => sum + item.quantity, 0))
const singleSource = computed(() => {
  const page = materials.value
  if (props.resultNo || !page || page.converts_components || page.next_cursor || page.data.length !== 1) return
  return page.data[0]
})
const output = computed(() => !props.resultNo && materials.value?.converts_components ? quantity.value : total.value)
const selectedSource = computed(() => !!materials.value?.converts_components || inputs.value.some(row => row.stock_in_operation_id === props.material?.id))
const missingMaterial = computed(() => !props.resultNo && !assembly.value && props.material && materials.value && !materials.value.next_cursor
  && !materials.value.data.some(row => row.stock_in_operation_id === props.material?.id))
const quantityError = computed(() => {
  if (props.resultNo) {
    for (const part of parts.value) {
      const count = replacements.value[part.stock_id]
      if (count == null) continue
      const issue = quantityIssue(part.item_code + ' 更换数量', count, 0)
      if (issue) return issue
      if (count > part.limit) {
        const reason = part.available_quantity === part.limit ? '可用库存' : '返修数量和单套用量'
        return `${part.item_code} 按${reason}最多可更换 ${part.limit} 件`
      }
    }
    return ''
  }
  if (assembly.value) {
    const { valid, limit } = assembly.value
    if (!valid) return '装配用量不完整，请核对 BOM'
    if (materials.value?.next_cursor && (!limit || (quantity.value ?? 0) > limit)) return '请加载更多物料后再派工'
    if (!limit) return '配件不足，无法装配一套'
    if (quantity.value == null) return ''
    return quantityIssue('装配体数量', quantity.value) || (quantity.value > limit ? `最多可装配 ${limit} 套` : '')
  }
  for (const row of materials.value?.data ?? []) {
    const count = quantities.value[row.stock_in_operation_id]
    if (count == null) continue
    const issue = quantityIssue(singleSource.value ? '派工数量' : row.item_code + ' 投入数量',
      count, singleSource.value ? 1 : 0, row.quantity)
    if (issue) return issue
  }
  return ''
})
const ready = computed(() => !quantityError.value && !needsSet.value && !loading.value && !loadError.value && total.value > 0
  && workerReady.value && !!worker.value
  && (processRepair || (!!process.value && (mainRepair || selectedSource.value) && (output.value ?? 0) > 0)))

async function matchProcessWorkshop() {
  const result = await queryWorkshopRecords('processes', 1, '', true, undefined, node.value, process.value)
  const match = result.data[0]
  if (!match) {
    loadError.value = '工艺未启用或超出授权范围'
    return false
  }
  changeWorkshop(match.workshop_code ?? undefined, match.group_code ?? undefined)
  return true
}

function useSources(page: Sources | RepairSources) {
  materials.value = page
  if (outsource.value && !processRepair) {
    process.value = page.outsource_process?.code ?? ''
    if (!process.value) loadError.value = '未获取到外发工艺，请刷新后重试'
  }
}

async function load(more = false) {
  if (loading.value || !taskId.value) return
  loading.value = true
  loadError.value = ''
  try {
    if (!more) {
      materials.value = undefined
      quantities.value = {}
      quantity.value = undefined
    }
    if (props.resultNo) {
      const page = await readDialog<RepairSources>('/workshop/repairs/stock-options', { result_no: props.resultNo })
      if (processRepair) {
        sharedGroup.value = page.original_process_group_code ?? undefined
        if (!workerReady.value) {
          loadError.value = '返修工艺缺少所属车间，请检查工艺配置'
          return
        }
      }
      useSources(page)
      return
    }
    const task_id = taskId.value
    if (!outsource.value) {
      if (!processSets.value) processSets.value = await readDialog<ProcessSetOptions>('/operation-tasks/process-sets', { task_id })
      if (needsSet.value) return
      if (processSets.value.process_set_id !== null) {
        if (!nextStep.value) {
          loadError.value = '工艺路线不可用，请刷新物料后重试'
          return
        }
        process.value = nextStep.value.process_code
      }
      if (!more && process.value && !await matchProcessWorkshop()) return
    }
    const next = await readDialog<Sources>('/workshop/assignments/stock-options', {
      task_id, process_code: process.value || undefined, balance_id: props.material?.id, after_id: materials.value?.next_cursor ?? 0,
    })
    if (more && materials.value) next.data = materials.value.data.concat(next.data)
    useSources(next)
  } catch (cause) {
    loadError.value = errorText(cause)
  } finally {
    loading.value = false
  }
}

function changeWorkshop(code?: string, group?: string) {
  if (workshop.value !== code || sharedGroup.value !== group) worker.value = ''
  sharedGroup.value = group
  workshop.value = code
}

async function dispatch() {
  if (!ready.value || saving.value) return
  const workerCode = worker.value
  if (!workerCode || !Number.isSafeInteger(total.value) || inputs.value.some(item => !Number.isSafeInteger(item.quantity))) {
    error.value = warnInput(workerCode ? '投入数量须为整数' : outsource.value ? '请选择加工商' : '请选择工人')
    return
  }
  if (props.resultNo) {
    if (await save('/workshop/repairs', '返修已派工', {
      worker_code: workerCode, quantity: total.value, process_code: mainRepair ? process.value : undefined,
      extra_items: extraItems.value,
    }, { result_no: props.resultNo })) emit('saved')
    return
  }
  if (!Number.isSafeInteger(output.value)) {
    error.value = warnInput('派工数量须为正整数')
    return
  }
  if (await save('/workshop/assignments', '派工成功', {
    worker_code: workerCode, materials: inputs.value, task_id: taskId.value, process_code: process.value, quantity: output.value,
  })) emit('saved')
}
onMounted(() => load())
</script>
<template>
  <OperationDialog :section="resultNo ? '返修安排' : '加工安排'" :summary="summary"
    :model-value="true" :title="title" @closed="emit('close')" :busy="saving">
    <ElForm v-if="material || resultNo" @input="error = ''" @change="error = ''" label-position="top" :disabled="saving || loading" class="dispatch-form"
      @submit.prevent>
      <LoadErrorAlert :message="loadError" :loading="loading" @retry="load(!!materials?.next_cursor)" />
      <ElText v-if="loading && !materials" type="info">加载加工信息中…</ElText>
      <ElAlert v-if="needsSet" type="warning" :closable="false"
        :title="auth.hasPermission(PROCESS_ROUTE.configure) ? '请先在「工序任务」中配置工艺。' : '请联系有权限的人员配置工艺路线。'" />
      <DialogFieldGrid v-else-if="processSets || resultNo || (outsource && materials)">
        <ElFormItem v-if="!outsource && (mainRepair || processSets?.process_set_id === null)" :label="mainRepair ? '返修工艺' : '加工工艺'" required>
          <StaffChoice v-model="process" kind="processes" :node="node"
            select-only-process @workshop="changeWorkshop" />
        </ElFormItem>
        <ElFormItem
          :label="outsource ? '加工商' : resultNo ? '返修工人' : '加工工人'" required>
          <ElSelect v-if="!workerReady" disabled :placeholder="processRepair ? '暂无可选工人' : '先选工艺'" />
          <ElSelect v-else-if="resultNo && !repairSource" disabled placeholder="请选择" />
          <StaffChoice v-else v-model="worker" kind="workers" :node="node" :workshop="workshop"
            :default-worker="repairSource?.original_worker_code" />
        </ElFormItem>
        <ElFormItem v-if="singleSource" label="派工数量" required>
          <div class="fluid-amount">
            <DialogQuantity label="派工数量" v-model="quantities[singleSource.stock_in_operation_id]" :controls="false"
              :min="1" :max="singleSource.quantity" placeholder="输入件数" />
            <ElButton link type="primary" @click="quantities[singleSource.stock_in_operation_id] = singleSource.quantity">全部</ElButton>
          </div>
        </ElFormItem>
        <ElFormItem v-if="assembly" label="装配体数量" required>
          <div class="fluid-amount">
            <DialogQuantity label="装配体数量" v-model="quantity" :controls="false" :min="1" :max="assembly.limit" placeholder="输入套数" />
            <ElButton link type="primary" :disabled="!assembly.limit" @click="quantity = assembly.limit">全部</ElButton>
          </div>
        </ElFormItem>
      </DialogFieldGrid>
      <DialogTable v-if="parts.length" title="更换配件" :rows="parts" row-key="stock_id" max-height="280">
        <template #actions><ElText type="info" size="small">选填，旧件等量报废</ElText></template>
        <ElTableColumn label="配件" min-width="106">
          <template #default="{ row }">
            {{ row.item_code }} · {{ row.item_name }}<br />
            <ElText type="info" size="small">可用 {{ row.available_quantity }} 件</ElText>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="limit" label="可更换" width="74" align="right" />
        <ElTableColumn label="更换数量" width="106">
          <template #default="{ row }">
            <DialogQuantity v-model="replacements[row.stock_id]" :controls="false" :min="0" :max="row.limit"
              :disabled="!row.limit" placeholder="0" :label="row.item_code + ' 更换数量'" :aria-label="row.item_code + ' 更换数量'" />
          </template>
        </ElTableColumn>
      </DialogTable>
      <ElAlert v-if="missingMaterial" type="warning" :closable="false" title="该工艺无可用物料，请刷新物料。" />
      <template v-if="!resultNo && materials && !singleSource && !missingMaterial">
        <DialogTable v-if="assembly" :rows="assembly.rows" row-key="item_code" max-height="280">
          <ElTableColumn label="配件" min-width="160">
            <template #default="{ row }">{{ row.item_code }} · {{ row.item_name }}</template>
          </ElTableColumn>
          <ElTableColumn prop="unit_usage" label="单套用量" width="100" align="right" />
          <ElTableColumn prop="available" label="可用数量" width="100" align="right" />
          <ElTableColumn label="投入数量" width="112" align="right">
            <template #default="{ row }">
              <strong v-if="Number.isSafeInteger(row.required) && row.required > 0"
                :class="{ shortage: row.required > row.available }">{{ row.required }}</strong>
              <span v-else>—</span>
            </template>
          </ElTableColumn>
        </DialogTable>
        <template v-else>
          <div class="details">
            按物料填写数量。
            <ElText v-if="total && !selectedSource" type="warning">请填写所选物料的投入量。</ElText>
          </div>
          <DialogTable :rows="materials.data" row-key="stock_in_operation_id" empty-text="当前无可用物料" max-height="280">
            <ElTableColumn label="物料" min-width="128">
              <template #default="{ row }">
                {{ row.item_code }}
                <ElTag v-if="row.stock_in_operation_id === material?.id" size="small">已选</ElTag>
              </template>
            </ElTableColumn>
            <ElTableColumn prop="quantity" label="数量" min-width="80" />
            <ElTableColumn label="投入数量" width="172">
              <template #default="{ row }">
                <div class="amount">
                  <DialogQuantity label="投入数量" v-model="quantities[row.stock_in_operation_id]" :controls="false" :min="0"
                    :max="row.quantity" placeholder="0" :aria-label="row.item_code + ' 投入数量'" />
                  <ElButton link type="primary" @click="quantities[row.stock_in_operation_id] = row.quantity">全部</ElButton>
                </div>
              </template>
            </ElTableColumn>
          </DialogTable>
        </template>
        <ElButton v-if="materials.next_cursor" link type="primary" @click="load(true)">更多物料</ElButton>
      </template>
    </ElForm>
    <ElAlert v-if="quantityError || error" type="error" :title="quantityError || error" :closable="false" />
    <template #leading>
      <ElText type="info">确认即交料</ElText>
      <div v-if="!resultNo && material && materials && !missingMaterial" class="summary">
        {{ materials.converts_components ? '装配' : '本次派工' }} <strong>{{ output || 0 }}</strong> {{ assembly ? '套' : '件' }}
      </div>
    </template>
    <template #footer>
      <ElButton v-if="material || resultNo" type="primary" :loading="saving" :disabled="!ready" @click="dispatch">
        {{ resultNo ? '确认返修' : '确认派工' }}
      </ElButton>
    </template>
  </OperationDialog>
</template>

<style scoped>
.dispatch-form { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.amount, .fluid-amount { display: flex; align-items: center; gap: 10px; }
.fluid-amount { width: 100%; min-width: 0; }
.fluid-amount :deep(.el-input-number) { flex: 1; }
.fluid-amount :deep(.el-input__inner) { text-align: left; }
.amount span { color: var(--erp-text-secondary); font-size: 13px; line-height: 1.6; }
.amount { flex-wrap: wrap; }
.amount :deep(.el-input-number) { width: 98px; max-width: 100%; }
.shortage { color: var(--el-color-danger); }
.summary { margin-right: auto; align-self: center; font-variant-numeric: tabular-nums; }
.summary strong { color: var(--el-color-primary); font-size: 18px; }
@media (max-width: 640px) {
  .summary { width: 100%; text-align: right; }
}
</style>
