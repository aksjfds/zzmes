<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { DialogQuantity, DialogTable, OperationDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { computed, onMounted, ref } from 'vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { PROCESS_ROUTE } from '@/permission/constants'
import { useAuthStore } from '@/stores/auth'
import { queryWorkshopRecords } from '@/features/workshop-catalog'
import { errorText, read, useWorkshopAction, type DispatchMaterial, type ProcessSetOptions, type Sources, type Task } from './workshop'
import StaffChoice from './StaffChoice.vue'

const props = defineProps<{
  task?: Pick<Task, 'id' | 'operation_node_code' | 'item_name'>
  resultNo?: string
  material?: DispatchMaterial
}>()
const emit = defineEmits<{ close: []; saved: [] }>()
const taskId = computed(() => props.material?.task_id ?? props.task?.id)
const node = computed(() => props.material?.operation_node_code ?? props.task?.operation_node_code)
const mainRepair = !!props.resultNo && !!props.material
const wholeRepair = !!props.resultNo && !mainRepair
const title = computed(() => props.resultNo
  ? (mainRepair ? '主流程返修 · ' : '整单返修 · ') + props.resultNo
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
const workshop = ref<string>()
const outsource = computed(() => node.value === 'OP-OUTSOURCE')
const quantity = ref<number>()
const materials = ref<Sources>()
const quantities = ref<Record<number, number>>({})
const inputs = computed(() => (materials.value?.data ?? []).map(row => ({
  stock_in_operation_id: row.stock_in_operation_id,
  quantity: quantities.value[row.stock_in_operation_id] ?? 0,
})).filter(item => item.quantity > 0))
const repairAvailable = computed(() => materials.value?.data.reduce((sum, row) => sum + row.available_quantity, 0) ?? 0)
const total = computed(() => props.resultNo
  ? wholeRepair ? repairAvailable.value : quantity.value ?? 0
  : inputs.value.reduce((sum, item) => sum + item.quantity, 0))
const singleSource = computed(() => {
  const page = materials.value
  if (props.resultNo || !page || page.converts_components || page.next_cursor || page.data.length !== 1) return
  return page.data[0]
})
const output = computed(() => !props.resultNo && materials.value?.converts_components ? quantity.value : total.value)
const selectedSource = computed(() => inputs.value.some(row => row.stock_in_operation_id === props.material?.id))
const missingMaterial = computed(() => props.material && materials.value && !materials.value.next_cursor
  && !materials.value.data.some(row => row.stock_in_operation_id === props.material?.id))
const quantityError = computed(() => {
  if (mainRepair && quantity.value != null) return quantityIssue('返修数量', quantity.value, 1, repairAvailable.value)
  if (props.resultNo) return ''
  if (materials.value?.converts_components && quantity.value != null) {
    const issue = quantityIssue('装配体数量', quantity.value)
    if (issue) return issue
  }
  for (const row of materials.value?.data ?? []) {
    const count = quantities.value[row.stock_in_operation_id]
    if (count == null) continue
    const issue = quantityIssue(singleSource.value ? '派工数量' : row.item_code + ' 投入数量',
      count, singleSource.value ? 1 : 0, row.available_quantity)
    if (issue) return issue
  }
  return ''
})
const ready = computed(() => !quantityError.value && !needsSet.value && !loading.value && !loadError.value && total.value > 0
  && !!worker.value
  && (wholeRepair || (!!process.value && (mainRepair || selectedSource.value) && (output.value ?? 0) > 0)))

async function matchProcessWorkshop() {
  const result = await queryWorkshopRecords('processes', 1, '', true, undefined, node.value, process.value)
  const match = result.data[0]
  if (!match) {
    loadError.value = '工艺未启用或超出授权范围'
    return false
  }
  workshop.value = match.workshop_code ?? undefined
  return true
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
      materials.value = await read<Sources>('/workshop/repairs/stock-options', { result_no: props.resultNo })
      return
    }
    const task_id = taskId.value
    if (!processSets.value) processSets.value = await read<ProcessSetOptions>('/operation-tasks/process-sets', { task_id })
    if (needsSet.value) return
    if (processSets.value.process_set_id !== null) {
      if (!nextStep.value) {
        loadError.value = '工艺路线不可用，请刷新物料后重试'
        return
      }
      process.value = nextStep.value.process_code
    }
    if (!more && process.value && !await matchProcessWorkshop()) return
    const next = await read<Sources>('/workshop/assignments/stock-options', {
      task_id, process_code: process.value || undefined, balance_id: props.material?.id, after_id: materials.value?.next_cursor ?? 0,
    })
    if (more && materials.value) next.data = materials.value.data.concat(next.data)
    materials.value = next
  } catch (cause) {
    loadError.value = errorText(cause)
  } finally {
    loading.value = false
  }
}

function changeWorkshop(code?: string) {
  if (workshop.value !== code) worker.value = ''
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
    if (await save('/workshop/repairs', '返修已派工', { worker_code: workerCode, quantity: total.value, process_code: mainRepair ? process.value : undefined }, { result_no: props.resultNo })) emit('saved')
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
  <OperationDialog section="加工安排"
    :summary="material ? {
      物料: material.item_name + ' · ' + material.item_code, 计划号: material.plan_no,
      厂编: formatFactoryCode(material), 可用: material.available_quantity + ' 件',
    } : { 物料: task?.item_name, 返修来源: resultNo }"
    :model-value="true" :title="title" @closed="emit('close')" :busy="saving">
    <ElForm v-if="material || resultNo" @input="error = ''" @change="error = ''" label-position="top" :disabled="saving || loading" class="dispatch-form"
      @submit.prevent>
      <LoadErrorAlert :message="loadError" :loading="loading" @retry="load(!!materials?.next_cursor)" />
      <ElText v-if="loading && !materials" type="info">加载加工信息中…</ElText>
      <ElText v-if="mainRepair" type="info">返修可分批派工，须按原流程复检。</ElText>
      <ElAlert v-if="needsSet" type="warning" :closable="false"
        :title="auth.hasPermission(PROCESS_ROUTE.configure) ? '请先在「工序任务」中配置工艺。' : '请联系有权限的人员配置工艺路线。'" />
      <div v-else-if="processSets || resultNo" class="fields">
        <ElFormItem v-if="nextStep" label="加工工艺">
          <strong>{{ nextStep.process_name }}</strong>　单价 {{ nextStep.unit_price }}
        </ElFormItem>
        <ElFormItem v-else-if="mainRepair || processSets?.process_set_id === null" :label="mainRepair ? '返修工艺' : '加工工艺'" required>
          <StaffChoice v-model="process" kind="processes" :node="node"
            select-only-process @workshop="changeWorkshop" />
        </ElFormItem>
        <ElFormItem :label="outsource ? '加工商' : '加工工人'" required>
          <ElSelect v-if="material && (outsource ? !process : !workshop)" disabled placeholder="先选工艺" />
          <StaffChoice v-else v-model="worker" kind="workers" :node="node" :workshop="workshop" />
        </ElFormItem>
        <ElFormItem v-if="resultNo" label="返修数量" required>
          <span v-if="wholeRepair">{{ repairAvailable }} 件</span>
          <div v-else class="amount">
            <DialogQuantity label="返修数量" v-model="quantity" :controls="false" :min="1" :max="repairAvailable" />
            <ElButton link type="primary" @click="quantity = repairAvailable">全部</ElButton>
            <span>可用 {{ repairAvailable }} 件</span>
          </div>
        </ElFormItem>
        <ElFormItem v-else-if="singleSource" label="派工数量" required>
          <div class="amount">
            <DialogQuantity label="派工数量" v-model="quantities[singleSource.stock_in_operation_id]" :controls="false"
              :min="1" :max="singleSource.available_quantity" placeholder="输入件数" />
            <ElButton link type="primary" @click="quantities[singleSource.stock_in_operation_id] = singleSource.available_quantity">全部</ElButton>
            <span v-if="singleSource.available_quantity !== material?.available_quantity">可用 {{ singleSource.available_quantity }} 件</span>
          </div>
        </ElFormItem>
        <ElFormItem v-if="!resultNo && materials?.converts_components" label="装配体数量" required>
          <DialogQuantity label="装配体数量" v-model="quantity" :controls="false" :min="1" placeholder="输入件数" />
        </ElFormItem>
      </div>
      <ElAlert v-if="missingMaterial" type="warning" :closable="false" title="该工艺无可用物料，请刷新物料。" />
      <template v-if="!resultNo && materials && !singleSource && !missingMaterial">
        <div v-if="!resultNo" class="details">
          {{ materials.converts_components ? '按实际用量填写子件，须含所选物料。' : '按物料填写数量。' }}
          <ElText v-if="total && !selectedSource" type="warning">请填写所选物料的投入量。</ElText>
        </div>
        <DialogTable :rows="materials.data" row-key="stock_in_operation_id" empty-text="当前无可用物料" max-height="280">
          <ElTableColumn label="物料" min-width="128">
            <template #default="{ row }">
              {{ row.item_code }}
              <ElTag v-if="row.stock_in_operation_id === material?.id" size="small">已选</ElTag>
            </template>
          </ElTableColumn>
          <ElTableColumn prop="available_quantity" label="可用量" min-width="80" />
          <ElTableColumn label="投入数量" width="172">
            <template #default="{ row }">
              <div class="amount">
                <DialogQuantity label="投入数量" v-model="quantities[row.stock_in_operation_id]" :controls="false" :min="0"
                  :max="row.available_quantity" placeholder="0" :aria-label="row.item_code + ' 投入数量'" />
                <ElButton link type="primary" @click="quantities[row.stock_in_operation_id] = row.available_quantity">全部</ElButton>
              </div>
            </template>
          </ElTableColumn>
        </DialogTable>
        <ElButton v-if="materials.next_cursor" link type="primary" @click="load(true)">更多物料</ElButton>
      </template>
    </ElForm>
    <ElAlert v-if="quantityError || error" type="error" :title="quantityError || error" :closable="false" />
    <template #leading>
      <ElText type="info">确认即交料</ElText>
      <div v-if="material && materials && !missingMaterial" class="summary">
        {{ materials.converts_components ? '装配' : mainRepair ? '本次返修' : '本次派工' }} <strong>{{ output || 0 }}</strong> 件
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
.amount { display: flex; align-items: center; gap: 10px; }
.amount span { color: var(--erp-text-secondary); font-size: 13px; line-height: 1.6; }
.fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.fields :deep(.el-form-item) { margin: 0; }
.amount { flex-wrap: wrap; }
.amount .el-input-number { width: 98px; }
.summary { margin-right: auto; align-self: center; font-variant-numeric: tabular-nums; }
.summary strong { color: var(--el-color-primary); font-size: 18px; }
@media (max-width: 640px) {
  .fields { grid-template-columns: minmax(0, 1fr); }
  .summary { width: 100%; text-align: right; }
}
</style>
