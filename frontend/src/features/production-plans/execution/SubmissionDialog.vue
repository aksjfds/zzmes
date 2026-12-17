<script setup lang="ts">
import { FormDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { operationName } from '@/features/process-designer'
import { onMounted, ref } from 'vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { errorText, read, useWorkshopAction, type Sources, type Submission, type ResultCounts } from './workshop'

const props = defineProps<{ execution: Submission }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const qc = props.execution.kind === 'quality_assignment'
const hours = ref<number>()
const timed = props.execution.kind !== 'quality_assignment' && props.execution.pay_type === 'time'
  && !props.execution.processing_record_no
const reference = { execution_type: props.execution.kind, execution_no: props.execution.no }
const { error, save, saving } = useWorkshopAction()
const loading = ref(false)
const loadError = ref('')
const targets = props.execution.kind === 'quality_assignment' ? [] : props.execution.targets
const target = ref(targets.length === 1 ? 0 : undefined)
const fields = { passed_quantity: '合格', repair_quantity: '返修', scrap_quantity: '报废', lost_quantity: '遗失' }
const empty = (): ResultCounts => ({ passed_quantity: 0, repair_quantity: 0, scrap_quantity: 0, lost_quantity: 0 })
const rows = ref<{ id?: number; label: string; quantity: number; counts: ResultCounts }[]>([])

async function load() {
  if (targets.length) return
  loading.value = true
  loadError.value = ''
  try {
    const sources = await read<Sources>('/workshop/executions/sources', {
      reference_type: props.execution.kind, record_no: props.execution.no,
    })
    if (!sources.data.length) {
      loadError.value = '未找到持料，请核对提交状态'
      return
    }
    rows.value = sources.converts_components
      ? [{ label: '组装产出', quantity: props.execution.quantity, counts: empty() }]
      : sources.data.map((source, index) => ({
        id: source.source_ledger_line_id, label: source.item_code + ' · 第 ' + (index + 1) + ' 项',
        quantity: source.quantity, counts: empty(),
      }))
  } catch (cause) {
    loadError.value = errorText(cause)
  } finally {
    loading.value = false
  }
}
function passAll() {
  for (const row of rows.value) row.counts = { ...empty(), passed_quantity: row.quantity }
  error.value = ''
}

async function submit() {
  if (saving.value) return
  if (timed && (hours.value == null || !Number.isFinite(hours.value) || hours.value < 0)) {
    error.value = warnInput('请填实际加工工时')
    return
  }
  const work = timed ? { actual_work_hours: hours.value } : {}
  if (targets.length) {
    const destination = target.value === undefined ? undefined : targets[target.value]
    if (!destination) { error.value = warnInput('请选择送检任务'); return }
    if (await save('/quality/inspections/send', '已开送检单，请到「物料交接」发出', {
      ...work, qc_task_id: destination.qc_task_id, qc_node_code: destination.qc_node_code,
    }, reference)) emit('saved')
    return
  }
  const totals = empty()
  for (const row of rows.value) {
    const values = Object.values(row.counts)
    if (values.some(n => !Number.isSafeInteger(n) || n < 0) || values.reduce((a, b) => a + b, 0) !== row.quantity) {
      error.value = warnInput(row.label + '  四项必填，合计应为 ' + row.quantity)
      return
    }
    for (const key of Object.keys(totals) as (keyof ResultCounts)[]) totals[key] += row.counts[key]
  }
  if (Object.values(totals).reduce((a, b) => a + b, 0) !== props.execution.quantity) {
    error.value = warnInput('来源合计与单据不符，请刷新')
    return
  }
  const allocations = rows.value.length > 1
    ? rows.value.map(row => ({ source_ledger_line_id: row.id, ...row.counts })) : []
  const result = qc
    ? await save('/quality/inspections/result', '质检结果已录入', { ...totals, allocations }, { quality_assignment_no: props.execution.no })
    : await save('/workshop/executions/result', '加工结果已录入', { ...totals, allocations, ...work }, reference)
  if (result) emit('saved')
}
onMounted(load)
</script>
<template>
  <FormDialog :model-value="true" :title="(qc ? '录入结果' : targets.length ? (targets[0]?.inspection_type === 'main' ? '复检' : '送检') : '录入') + ' · ' + execution.no + ' · ' + execution.quantity + ' 件'" @closed="emit('close')" size="lg" :busy="saving">
    <LoadErrorAlert :message="loadError" :loading="loading" @retry="load" />
    <ElForm v-if="!loading && !loadError" :disabled="saving" label-position="top">
      <ElFormItem v-if="timed" label="实际工时" required>
        <ElInputNumber v-model="hours" :min="0" :max="99999999.9999" :precision="4" :controls="false" placeholder="小时" />
      </ElFormItem>
      <ElFormItem v-if="targets.length" label="送检任务">
        <ElSelect v-model="target">
          <ElOption v-for="(option, index) in targets" :key="index" :value="index"
            :label="[index + 1, operationName(option.qc_node_code), option.workshop_code].join(' · ')" />
        </ElSelect>
      </ElFormItem>
      <ElButton v-if="rows.length" type="primary" plain @click="passAll">全部合格</ElButton>
      <fieldset v-for="row in rows" :key="row.label">
        <legend>{{ row.label }} · {{ row.quantity }} 件</legend>
        <ElFormItem v-for="(label, field) in fields" :key="field" :label="label">
          <ElInputNumber v-model="row.counts[field]" :precision="0" :min="0" :max="row.quantity" />
        </ElFormItem>
      </fieldset>
    </ElForm>
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer>
      <ElButton type="primary" :loading="saving || loading" :disabled="!!loadError || loading" @click="submit">
        {{ targets.length ? '确认送检' : '确认录入' }}
      </ElButton>
    </template>
  </FormDialog>
</template>
<style scoped>
fieldset { margin-top: 12px; display: flex; gap: 12px; flex-wrap: wrap; border: 1px solid var(--el-border-color); }
</style>
