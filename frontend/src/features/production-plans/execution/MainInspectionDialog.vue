<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { DialogQuantity, OperationDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { computed, ref } from 'vue'
import { operationName } from '@/features/process-designer'
import { useWorkshopAction, type DispatchMaterial } from './workshop'

const { material } = defineProps<{ material: DispatchMaterial }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const { error, saving, save } = useWorkshopAction()
const target = ref(material.main_targets.length === 1 ? material.main_targets[0]?.qc_task_id : undefined)
const quantity = ref(material.available_quantity)

const issue = computed(() => quantityIssue('送检数量', quantity.value, 1, material.available_quantity))

async function submit() {
  if (issue.value) return
  if (!target.value) {
    error.value = warnInput('请选择送检目标')
    return
  }
  if (await save('/quality/inspections/send-main', '已开送检单，请到「物料交接」发出', {
    task_id: material.task_id, balance_id: material.id, qc_task_id: target.value, quantity: quantity.value,
  })) emit('saved')
}
</script>

<template>
  <OperationDialog section="送检信息"
    :summary="{ 计划号: material.plan_no, 物料: material.item_name, 可送检: material.available_quantity + ' 件' }"
    :model-value="true" title="主流程送检" @closed="emit('close')" :busy="saving">
    <ElForm @change="error = ''" :disabled="saving" label-position="top" @submit.prevent>
      <ElFormItem label="送检目标" required>
        <ElSelect v-model="target" placeholder="选择检验工序">
          <ElOption v-for="(option, index) in material.main_targets" :key="option.qc_task_id" :value="option.qc_task_id"
            :label="[index + 1, operationName(option.qc_node_code), option.workshop_code].join(' · ')" />
        </ElSelect>
      </ElFormItem>
      <ElFormItem label="送检数量" required :error="issue">
        <DialogQuantity label="送检数量" v-model="quantity" :min="1" :max="material.available_quantity" />
      </ElFormItem>
    </ElForm>
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer>
      <ElButton type="primary" :loading="saving" :disabled="!!issue" @click="submit">确认送检</ElButton>
    </template>
  </OperationDialog>
</template>
