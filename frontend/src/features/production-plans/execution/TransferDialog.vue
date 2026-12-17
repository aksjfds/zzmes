<script setup lang="ts">
import { ref } from 'vue'
import { useCommand } from '@/api/command'
import { operationName } from '@/features/process-designer'
import { FormDialog } from '@/shared/dialog'
import type { TransferMaterial } from '../api/materials'

const { material } = defineProps<{ material: TransferMaterial }>()
defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const targets = material.transfer_targets
const batches = material.transfer_batches
const target = ref(targets.length === 1 ? targets[0]?.task_id : undefined)
const result = ref(batches.length === 1 ? batches[0]?.result_no : undefined)

function save() {
  if (!target.value || !result.value) return false
  return submit('post', '/material-documents/internal', { result_no: result.value, target_task_id: target.value })
}
</script>

<template>
  <FormDialog title="工序移料" size="sm" :submit="save" :disabled="!target || !result"
    submit-text="确认开单" success-message="移料单已创建，请到「物料交接」发出"
    @closed="$emit('close')" @success="$emit('saved')">
    <p>{{ material.item_code }} · {{ material.item_name }}　<strong v-if="batches.length === 1">{{ batches[0]?.quantity }} 件</strong></p>
    <ElForm label-position="top" @submit.prevent>
      <ElFormItem v-if="batches.length > 1" label="移料批次" required>
        <ElSelect v-model="result" placeholder="选择批次">
          <ElOption v-for="(batch, index) in batches" :key="batch.result_no" :value="batch.result_no"
            :label="`第${index + 1} 批 · ${batch.quantity} 件`" />
        </ElSelect>
      </ElFormItem>
      <ElFormItem label="下一工序" required>
        <ElSelect v-model="target" placeholder="选择工序">
          <ElOption v-for="option in targets" :key="option.task_id" :value="option.task_id"
            :label="operationName(option.operation_node_code)" />
        </ElSelect>
      </ElFormItem>
    </ElForm>
  </FormDialog>
</template>
