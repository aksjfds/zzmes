<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { computed, ref } from 'vue'
import { useCommand } from '@/api/command'
import { operationName } from '@/features/process-designer'
import { DialogQuantity, OperationDialog } from '@/shared/dialog'
import type { TransferMaterial } from '../api/materials'

const { material } = defineProps<{ material: TransferMaterial }>()
defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const targets = material.transfer_targets
const target = ref(targets.length === 1 ? targets[0]?.task_id : undefined)
const quantity = ref(material.transfer_quantity)

const issue = computed(() => quantityIssue('移料数量', quantity.value, 1, material.transfer_quantity))

function save() {
  if (!target.value || issue.value) return false
  return submit('post', '/material-documents/internal', { balance_id: material.id, quantity: quantity.value, target_task_id: target.value })
}
</script>

<template>
  <OperationDialog section="移料信息"
    :summary="{
      物料: material.item_code + ' · ' + material.item_name,
      可移料: material.transfer_quantity + ' 件',
    }"
    title="工序移料" :submit="save" :disabled="!target || !!issue"
    submit-text="确认开单" success-message="移料单已创建，请到「物料交接」发出"
    @closed="$emit('close')" @success="$emit('saved')">
    <ElForm label-position="top" @submit.prevent>
      <ElFormItem label="移料数量" required :error="issue">
        <DialogQuantity label="移料数量" v-model="quantity" :max="material.transfer_quantity" />
      </ElFormItem>
      <ElFormItem label="下一工序" required>
        <ElSelect v-model="target" placeholder="选择工序">
          <ElOption v-for="option in targets" :key="option.task_id" :value="option.task_id"
            :label="operationName(option.operation_node_code)" />
        </ElSelect>
      </ElFormItem>
    </ElForm>
  </OperationDialog>
</template>
