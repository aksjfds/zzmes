<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { DialogFieldGrid, OperationDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { operationName } from '@/features/engineering'
import { computed, onMounted, ref } from 'vue'
import {
  errorText,
  inspectionPreview,
  readDialog,
  stampRemaining,
  useWorkshopAction,
  type InspectionDestination,
  type Task,
} from '@/features/execution'

const props = defineProps<{ task: Task; output: boolean }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const { saving, error, save } = useWorkshopAction()
const quantity = ref<number>()
const remaining = computed(() => stampRemaining(props.task))
const action = props.output ? '出料' : '投料'
const targets = ref<InspectionDestination[]>([])
const target = ref<number>()
const loading = ref(props.output)
onMounted(async () => {
  if (!props.output) return
  try {
    const { data } = await readDialog<{ data: InspectionDestination[] }>('/workshop/stamp-outputs', { task_id: props.task.id })
    targets.value = data
    if (data.length === 1) target.value = data[0]?.qc_task_id
    if (!data.length) error.value = '冲压下一步没有可用的质检工序'
  } catch (cause) {
    error.value = errorText(cause)
  } finally {
    loading.value = false
  }
})

function validQuantity() {
  if (saving.value || (props.output && !target.value)) return false
  const amount = quantity.value
  if (amount != null && amount > remaining.value) {
    error.value = warnInput(remaining.value === props.task.task_quantity
      ? `${action}数量不能超过计划数 ${props.task.task_quantity} 件`
      : `计划 ${props.task.task_quantity} 件，扣除已投料和已出料后，本次最多可${action} ${remaining.value} 件`)
    return false
  }
  const issue = quantityIssue(action + '数量', amount)
  if (issue) {
    error.value = warnInput(issue)
    return false
  }
  return true
}

function preview() {
  const destination = targets.value.find(item => item.qc_task_id === target.value)
  if (!destination || !validQuantity() || quantity.value == null) return false
  return inspectionPreview(props.task, quantity.value, destination.qc_node_code)
}

async function submit() {
  if (!validQuantity()) return false
  const body = { task_id: props.task.id, quantity: quantity.value }
  const result = props.output
    ? await save('/workshop/stamp-outputs', '送检单已发出', { ...body, qc_task_id: target.value })
    : await save('/workshop/stamp-inputs', '投料成功', body)
  if (result) emit('saved')
  return !!result
}
</script>

<template>
  <OperationDialog :section="action + '信息'"
    :summary="{
      计划号: task.plan_no, 厂编: formatFactoryCode(task), 物料: task.item_code + ' · ' + task.item_name,
      计划: task.task_quantity, 已投料: task.stamp_input_quantity, 已出料: task.stamp_output_quantity, 剩余: remaining + ' 件',
    }"
    :model-value="true" :title="'生产' + action" @closed="emit('close')" :busy="saving"
    :preview="output ? preview : undefined" :submit="submit" :submit-text="output ? '确认发出' : '确认投料'" :disabled="!remaining || (output && !target)">
    <ElForm label-position="top" :disabled="saving || loading" @submit.prevent="!output && submit()">
      <DialogFieldGrid>
        <ElFormItem v-if="output" label="送检工序" required>
          <ElSelect v-model="target" :loading="loading" :disabled="targets.length < 2" placeholder="选择质检工序">
            <ElOption v-for="(option, index) in targets" :key="option.qc_task_id" :value="option.qc_task_id"
              :label="(targets.length > 1 ? (index + 1) + ' · ' : '') + operationName(option.qc_node_code)" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem :label="'本次' + action" required>
          <ElInputNumber :key="Number(loading)" v-model="quantity" :disabled="output && !targets.length" :controls="false" placeholder="请输入件数" @input="error = ''" />
        </ElFormItem>
      </DialogFieldGrid>
    </ElForm>
    <ElText v-if="!output" type="info">投料后可在「派工」中安排加工。</ElText>
    <ElAlert v-if="error" type="error" :title="error" :closable="false" />
  </OperationDialog>
</template>
