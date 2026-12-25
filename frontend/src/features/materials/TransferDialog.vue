<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { computed, ref } from 'vue'
import { useCommand } from '@/shared/api/command'
import { operationName } from '@/features/engineering'
import { DialogFieldGrid, DialogQuantity, OperationDialog } from '@/shared/dialog'
import { handoffPreview } from '@/features/documents'
import type { TransferMaterial } from '@/features/inventory'

const { material } = defineProps<{ material: TransferMaterial }>()
defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const targets = material.transfer_targets
const target = ref(targets.length === 1 ? targets[0]?.task_id : undefined)
const quantity = ref(material.transfer_quantity)

const issue = computed(() => quantityIssue('移料数量', quantity.value, 1, material.transfer_quantity))

function preview() {
  const next = targets.find(option => option.task_id === target.value)
  if (!next || issue.value) return false
  return handoffPreview('operation_transfer', [{
    ...material, quantity: quantity.value, plan_no: material.plan_no ?? undefined,
    source: material.operation_node_code ? operationName(material.operation_node_code) : undefined,
    destination: operationName(next.operation_node_code),
  }])
}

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
    :preview="preview" submit-text="确认发出" success-message="移料单已发出"
    @closed="$emit('close')" @success="$emit('saved')">
    <ElForm label-position="top" @submit.prevent>
      <DialogFieldGrid>
        <ElFormItem label="移料数量" required :error="issue">
          <DialogQuantity label="移料数量" v-model="quantity" :max="material.transfer_quantity" />
        </ElFormItem>
        <ElFormItem label="下一工序" required>
          <ElSelect v-model="target" placeholder="选择工序">
            <ElOption v-for="option in targets" :key="option.task_id" :value="option.task_id"
              :label="operationName(option.operation_node_code)" />
          </ElSelect>
        </ElFormItem>
      </DialogFieldGrid>
    </ElForm>
  </OperationDialog>
</template>
