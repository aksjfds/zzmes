<script setup lang="ts">
import { FormDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { computed, onMounted, ref } from 'vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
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
const processSets = ref<ProcessSetOptions>()
const needsSet = computed(() => processSets.value?.requires_process_set && processSets.value.process_set_id === null)
const members = computed(() => processSets.value?.data.find(r => r.id === processSets.value?.process_set_id)
  ?.members.filter(member => props.material?.remaining_processes.includes(member.process_code)))
const process = ref('')
const worker = ref('')
const workshop = ref<string>()
const outsource = computed(() => node.value === 'OP-OUTSOURCE')
const quantity = ref<number>()
const materials = ref<Sources>()
const quantities = ref<Record<number, number>>({})
const sources = computed(() => (materials.value?.data ?? []).map(row => ({
  stock_in_operation_id: row.stock_in_operation_id,
  source_ledger_line_id: row.source_ledger_line_id,
  quantity: wholeRepair ? row.quantity : quantities.value[row.source_ledger_line_id] ?? 0,
})).filter(source => source.quantity > 0))
const total = computed(() => sources.value.reduce((sum, source) => sum + source.quantity, 0))
const singleSource = computed(() => {
  const page = materials.value
  if (wholeRepair || !page || page.converts_components || page.next_cursor || page.data.length !== 1) return
  return page.data[0]
})
const output = computed(() => !props.resultNo && materials.value?.converts_components ? quantity.value : total.value)
const selectedSource = computed(() => sources.value.some(row => row.stock_in_operation_id === props.material?.id))
const missingMaterial = computed(() => props.material && materials.value && !materials.value.next_cursor
  && !materials.value.data.some(row => row.stock_in_operation_id === props.material?.id))
const ready = computed(() => !needsSet.value && !loading.value && !loadError.value && total.value > 0
  && !!worker.value
  && (wholeRepair || (!!process.value && selectedSource.value && (output.value ?? 0) > 0)))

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
    if (processSets.value.process_set_id !== null && !process.value) {
      if (!members.value?.length) loadError.value = '工艺集合不可用，请核对权限和配置'
      return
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

function changeProcess() {
  error.value = ''
  workshop.value = undefined
  worker.value = ''
  void load()
}
async function dispatch() {
  if (!ready.value || saving.value) return
  const workerCode = worker.value
  if (!workerCode || !sources.value.length || sources.value.some(source => !Number.isSafeInteger(source.quantity))) {
    error.value = warnInput(outsource.value ? '请选择加工商和投入来源' : '请选择工人和投入来源')
    return
  }
  const body = { worker_code: workerCode, sources: sources.value }
  if (props.resultNo) {
    if (await save('/workshop/repairs', '返修已派工', { ...body, process_code: mainRepair ? process.value : undefined }, { result_no: props.resultNo })) emit('saved')
    return
  }
  if (!Number.isSafeInteger(output.value)) {
    error.value = warnInput('派工数量须为正整数')
    return
  }
  if (await save('/workshop/assignments', '派工成功', {
    ...body, task_id: taskId.value, process_code: process.value, quantity: output.value,
  })) emit('saved')
}
onMounted(() => load())
</script>
<template>
  <FormDialog :model-value="true" :title="title" @closed="emit('close')" size="md" :busy="saving">
    <ElForm v-if="material || resultNo" label-position="top" :disabled="saving || loading" class="dispatch-form"
      @submit.prevent>
      <div v-if="material" class="material-summary">
        <div>
          <strong>{{ material.item_name }}</strong> · {{ material.item_code }}
          <div class="details">计划号 {{ material.plan_no }}　厂编 {{ material.product_code }}</div>
        </div>
        <span class="available">可用 <strong>{{ material.available_quantity }}</strong> 件</span>
      </div>
      <LoadErrorAlert :message="loadError" :loading="loading" @retry="load(!!materials?.next_cursor)" />
      <ElText v-if="loading && !materials" type="info">加载加工信息中…</ElText>
      <ElText v-if="mainRepair" type="info">返修可分批派工，须按原流程复检。</ElText>
      <ElAlert v-if="needsSet" type="warning" :closable="false"
        title="请先在「工序任务」中配置工艺。" />
      <div v-else-if="processSets || resultNo" class="fields">
        <ElFormItem v-if="members" label="加工工艺" required>
          <ElSelect v-model="process" placeholder="选择加工工艺" @change="changeProcess">
            <ElOption v-for="item in members" :key="item.process_code" :value="item.process_code"
              :label="item.process_name + ' · 单价 ' + item.unit_price" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem v-else-if="mainRepair || processSets?.process_set_id === null" :label="mainRepair ? '返修工艺' : '加工工艺'" required>
          <StaffChoice v-model="process" kind="processes" :node="node"
            select-only-process @workshop="changeWorkshop" />
        </ElFormItem>
        <ElFormItem :label="outsource ? '加工商' : '加工工人'" required>
          <ElSelect v-if="material && (outsource ? !process : !workshop)" disabled placeholder="先选工艺" />
          <StaffChoice v-else v-model="worker" kind="workers" :node="node" :workshop="workshop" />
        </ElFormItem>
        <ElFormItem v-if="singleSource" :label="mainRepair ? '返修数量' : '派工数量'" required>
          <div class="amount">
            <ElInputNumber v-model="quantities[singleSource.source_ledger_line_id]" :controls="false"
              :min="0" :max="singleSource.available_quantity" :precision="0" placeholder="输入件数" />
            <ElButton link type="primary" @click="quantities[singleSource.source_ledger_line_id] = singleSource.available_quantity">全部</ElButton>
            <span v-if="singleSource.available_quantity !== material?.available_quantity">可用 {{ singleSource.available_quantity }} 件</span>
          </div>
        </ElFormItem>
        <ElFormItem v-if="!resultNo && materials?.converts_components" label="装配体数量" required>
          <ElInputNumber v-model="quantity" :controls="false" :min="1" :precision="0" placeholder="输入件数" />
        </ElFormItem>
      </div>
      <ElAlert v-if="missingMaterial" type="warning" :closable="false" title="该工艺无可用来源，请换工艺或刷新物料。" />
      <template v-if="materials && !singleSource && !missingMaterial">
        <div v-if="!resultNo" class="details">
          {{ materials.converts_components ? '按实际用量填写子件，须含所选物料。' : '按批次填数量，系统自动合计。' }}
          <ElText v-if="total && !selectedSource" type="warning">请填写所选物料的投入量。</ElText>
        </div>
        <ElTable :data="materials.data" row-key="source_ledger_line_id" empty-text="当前无可用来源" max-height="280">
          <ElTableColumn type="index" label="批次" width="62" />
          <ElTableColumn v-if="resultNo || materials.converts_components" label="物料" min-width="128">
            <template #default="{ row }">
              {{ row.item_code }}
              <ElTag v-if="row.stock_in_operation_id === material?.id" size="small">已选</ElTag>
            </template>
          </ElTableColumn>
          <ElTableColumn prop="available_quantity" label="可用量" min-width="80" />
          <ElTableColumn label="投入数量" width="172">
            <template #default="{ row }">
              <span v-if="wholeRepair">{{ row.quantity }}</span>
              <div v-else class="amount">
                <ElInputNumber v-model="quantities[row.source_ledger_line_id]" :controls="false" :min="0"
                  :max="row.available_quantity" :precision="0" placeholder="0" :aria-label="row.item_code + ' 投入数量'" />
                <ElButton link type="primary" @click="quantities[row.source_ledger_line_id] = row.available_quantity">全部</ElButton>
              </div>
            </template>
          </ElTableColumn>
        </ElTable>
        <ElButton v-if="materials.next_cursor" link type="primary" @click="load(true)">更多批次</ElButton>
      </template>
    </ElForm>
    <ElAlert v-if="error" type="error" :title="error" :closable="false" />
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
  </FormDialog>
</template>

<style scoped>
.available { white-space: nowrap; color: var(--erp-text-secondary); }
.available strong { color: var(--el-color-primary); }
.dispatch-form { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.material-summary, .amount { display: flex; align-items: center; gap: 10px; }
.material-summary {
  justify-content: space-between;
  padding: 12px 16px;
  background: var(--erp-surface-muted);
  border-radius: 8px;
  overflow-wrap: anywhere;
}
.material-summary strong { font-size: 16px; }
.details, .amount span { color: var(--erp-text-secondary); font-size: 13px; line-height: 1.6; }
.material-summary .details { margin-top: 4px; }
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
