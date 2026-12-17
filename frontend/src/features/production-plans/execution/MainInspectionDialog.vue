<script setup lang="ts">
import { FormDialog } from '@/shared/dialog'
import { warnInput } from '@/shared/feedback/actionMessage'
import { ref } from 'vue'
import { operationName } from '@/features/process-designer'
import { useWorkshopAction, type DispatchMaterial } from './workshop'

const { material } = defineProps<{ material: DispatchMaterial }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const { error, saving, save } = useWorkshopAction()
const target = ref(material.main_targets.length === 1 ? material.main_targets[0]?.qc_task_id : undefined)
const quantity = ref(material.available_quantity)

async function submit() {
  if (!target.value || !Number.isSafeInteger(quantity.value) || quantity.value < 1 || quantity.value > material.available_quantity) {
    error.value = warnInput('请选择送检目标，件数须为可用范围内的整数')
    return
  }
  if (await save('/quality/inspections/send-main', '已开主流程送检单，请到「物料交接」发出', {
    task_id: material.task_id, balance_id: material.id, qc_task_id: target.value, quantity: quantity.value,
  })) emit('saved')
}
</script>

<template>
  <FormDialog :model-value="true" title="主流程送检" @closed="emit('close')" size="sm" :busy="saving">
    <p>{{ material.plan_no }} · {{ material.item_name }} · 可送检 {{ material.available_quantity }} 件</p>
    <ElForm :disabled="saving" label-position="top" @submit.prevent>
      <ElFormItem label="送检目标" required>
        <ElSelect v-model="target" placeholder="选择检验工序">
          <ElOption v-for="(option, index) in material.main_targets" :key="option.qc_task_id" :value="option.qc_task_id"
            :label="[index + 1, operationName(option.qc_node_code), option.workshop_code].join(' · ')" />
        </ElSelect>
      </ElFormItem>
      <ElFormItem label="送检数量" required>
        <ElInputNumber v-model="quantity" :precision="0" :min="1" :max="material.available_quantity" />
      </ElFormItem>
      <ElText type="info">可分批送检，系统自动合并可用来源。</ElText>
    </ElForm>
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer>
      <ElButton type="primary" :loading="saving" @click="submit">确认送检</ElButton>
    </template>
  </FormDialog>
</template>
