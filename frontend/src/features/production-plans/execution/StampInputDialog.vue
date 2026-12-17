<script setup lang="ts">
import { FormDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { computed, ref } from 'vue'
import { useWorkshopAction, type Task } from './workshop'

const props = defineProps<{ task: Task }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const { saving, error, save } = useWorkshopAction()
const quantity = ref<number>()
const remaining = computed(() => props.task.task_quantity - (props.task.stamp_input_quantity ?? props.task.task_quantity))

async function submit() {
  if (saving.value) return false
  const amount = quantity.value
  if (!amount || !Number.isSafeInteger(amount) || amount < 1 || amount > remaining.value) {
    error.value = warnInput('请输入 1 至 ' + remaining.value + ' 之间的整数')
    return false
  }
  const result = await save('/workshop/stamp-inputs', '投料成功', { task_id: props.task.id, quantity: amount })
  if (result) emit('saved')
  return !!result
}
</script>

<template>
  <FormDialog :model-value="true" title="生产投料" @closed="emit('close')" size="sm" :busy="saving"
    :submit="submit" submit-text="确认投料" :disabled="!remaining">
    <ElForm label-width="100px" :disabled="saving" @submit.prevent="submit">
      <ElFormItem label="计划号">{{ task.plan_no }}</ElFormItem>
      <ElFormItem label="产品厂编">{{ task.product_code }}</ElFormItem>
      <ElFormItem label="物料">{{ task.item_code }} · {{ task.item_name }}</ElFormItem>
      <ElFormItem label="已投 / 计划">{{ task.stamp_input_quantity }} / {{ task.task_quantity }} 件</ElFormItem>
      <ElFormItem label="剩余可投"><strong>{{ remaining }} 件</strong></ElFormItem>
      <ElFormItem label="本次投料" required>
        <ElInputNumber v-model="quantity" :controls="false" placeholder="请输入件数" @change="error = ''" />
      </ElFormItem>
    </ElForm>
    <ElText type="info">投料后可在「派工」中安排加工。</ElText>
    <ElAlert v-if="error" type="error" :title="error" :closable="false" />
  </FormDialog>
</template>
