<script setup lang="ts">
import { quantityIssue, totalIssue } from '@/shared/feedback/quantityMessage'
import { DialogQuantity, OperationDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { operationName } from '@/features/process-designer'
import { computed, ref } from 'vue'
import { useWorkshopAction, type Submission, type ResultCounts } from './workshop'

const props = defineProps<{ execution: Submission }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const qc = props.execution.kind === 'quality_assignment'
const hours = ref<number>()
const timed = props.execution.kind !== 'quality_assignment' && props.execution.pay_type === 'time'
  && !props.execution.processing_record_no
const reference = { execution_type: props.execution.kind, execution_no: props.execution.no }
const { error, save, saving } = useWorkshopAction()
const targets = props.execution.kind === 'quality_assignment' ? [] : props.execution.targets
const target = ref(targets.length === 1 ? 0 : undefined)
const fields = { passed_quantity: '合格', repair_quantity: '返修', scrap_quantity: '报废', lost_quantity: '遗失' }
const empty = (): ResultCounts => ({ passed_quantity: 0, repair_quantity: 0, scrap_quantity: 0, lost_quantity: 0 })
const counts = ref(empty())

function passAll() {
  counts.value = { ...empty(), passed_quantity: props.execution.quantity }
  error.value = ''
}

const inputIssue = computed(() => {
  if (timed && hours.value != null) {
    if (!Number.isFinite(hours.value) || hours.value < 0) return '实际工时须为零或正数'
    if (hours.value > 99999999.9999) return '实际工时不能超过 99999999.9999 小时'
    if (Number(hours.value.toFixed(4)) !== hours.value) return '实际工时最多保留 4 位小数'
  }
  if (!targets.length) {
    for (const key of Object.keys(fields) as (keyof ResultCounts)[]) {
      const issue = quantityIssue(fields[key] + '数量', counts.value[key], 0, props.execution.quantity)
      if (issue) return issue
    }
  }
  return ''
})

async function submit() {
  if (saving.value || inputIssue.value) return
  if (timed && hours.value == null) {
    error.value = warnInput('请填写实际工时')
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
  const total = Object.values(counts.value).reduce((a, b) => a + b, 0)
  const issue = totalIssue('应录入', props.execution.quantity, total)
  if (issue) {
    error.value = warnInput(issue)
    return
  }
  const result = qc
    ? await save('/quality/inspections/result', '质检结果已录入', counts.value, { quality_assignment_no: props.execution.no })
    : await save('/workshop/executions/result', '加工结果已录入', { ...counts.value, ...work }, reference)
  if (result) emit('saved')
}
</script>
<template>
  <OperationDialog :section="targets.length ? '送检信息' : '判定数量'"
    :summary="{ 单号: execution.no, 数量: execution.quantity + ' 件' }"
    :model-value="true" :title="(qc ? '录入结果' : targets.length ? (targets[0]?.inspection_type === 'main' ? '复检' : '送检') : '录入')" @closed="emit('close')" :busy="saving">
    <ElForm @input="error = ''" @change="error = ''" :disabled="saving" label-position="top">
      <ElFormItem v-if="timed" label="实际工时" required>
        <ElInputNumber v-model="hours" :controls="false" placeholder="小时" />
      </ElFormItem>
      <ElFormItem v-if="targets.length" label="送检任务">
        <ElSelect v-model="target">
          <ElOption v-for="(option, index) in targets" :key="index" :value="index"
            :label="[index + 1, operationName(option.qc_node_code), option.workshop_code].join(' · ')" />
        </ElSelect>
      </ElFormItem>
      <ElButton v-if="!targets.length" type="primary" plain @click="passAll">全部合格</ElButton>
      <fieldset v-if="!targets.length">
        <ElFormItem v-for="(label, field) in fields" :key="field" :label="label">
          <DialogQuantity :label="label + '数量'" v-model="counts[field]" :min="0" :max="execution.quantity" />
        </ElFormItem>
      </fieldset>
    </ElForm>
    <ElAlert v-if="inputIssue || error" :title="inputIssue || error" type="error" :closable="false" />
    <template #footer>
      <ElButton type="primary" :loading="saving" :disabled="!!inputIssue" @click="submit">
        {{ targets.length ? '确认送检' : '确认录入' }}
      </ElButton>
    </template>
  </OperationDialog>
</template>
<style scoped>
fieldset {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(144px, 100%), 1fr));
  min-width: 0;
  margin: 12px 0 0;
  padding: 16px;
  gap: 12px;
  background: var(--erp-surface-muted);
  border: 1px solid var(--erp-border);
  border-radius: 12px;
}
</style>
