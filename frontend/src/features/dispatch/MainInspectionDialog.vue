<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { DialogFieldGrid, DialogQuantity, OperationDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { computed, ref } from 'vue'
import { operationName } from '@/features/engineering'
import { inspectionPreview, useWorkshopAction, type DispatchMaterial } from '@/features/execution'

const { material } = defineProps<{ material: DispatchMaterial }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const { error, saving, save } = useWorkshopAction()
const target = ref(material.main_targets.length === 1 ? material.main_targets[0]?.qc_task_id : undefined)
const quantity = ref(material.inspectable_quantity)

const issue = computed(() => quantityIssue('送检数量', quantity.value, 1, material.inspectable_quantity))

function preview() {
  const destination = material.main_targets.find(item => item.qc_task_id === target.value)
  if (!destination) {
    error.value = warnInput('请选择送检目标')
    return false
  }
  if (issue.value) return false
  return inspectionPreview(material, quantity.value, destination.qc_node_code)
}

async function submit() {
  if (issue.value || !target.value) return
  if (await save('/quality/inspections/send-main', '送检单已发出', {
    task_id: material.task_id, balance_id: material.id, qc_task_id: target.value, quantity: quantity.value,
  })) emit('saved')
}
</script>

<template>
  <OperationDialog section="送检信息" :preview="preview" :disabled="!!issue"
    :summary="{ 计划号: material.plan_no, 物料: material.item_name, 可送检: material.inspectable_quantity + ' 件' }"
    :model-value="true" title="送检" @closed="emit('close')" :busy="saving">
    <ElForm @change="error = ''" :disabled="saving" label-position="top" @submit.prevent>
      <DialogFieldGrid>
        <ElFormItem label="送检目标" required>
          <ElSelect v-model="target" placeholder="选择检验工序">
            <ElOption v-for="(option, index) in material.main_targets" :key="option.qc_task_id" :value="option.qc_task_id"
              :label="[index + 1, operationName(option.qc_node_code), option.workshop_code].join(' · ')" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="送检数量" required :error="issue">
          <DialogQuantity label="送检数量" v-model="quantity" :min="1" :max="material.inspectable_quantity" />
        </ElFormItem>
      </DialogFieldGrid>
    </ElForm>
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer>
      <ElButton type="primary" :loading="saving" :disabled="!!issue" @click="submit">确认发出</ElButton>
    </template>
  </OperationDialog>
</template>
