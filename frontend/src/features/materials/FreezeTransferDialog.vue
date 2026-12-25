<script setup lang="ts">
import { ref } from 'vue'
import { useCommand } from '@/shared/api/command'
import { inspectionCodes, operationName } from '@/features/engineering'
import { OperationDialog } from '@/shared/dialog'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { handoffPreview } from '@/features/documents'
import type { FreezeMaterial } from '@/features/inventory'

const { material } = defineProps<{ material: FreezeMaterial }>()
defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const qcNode = ref<string>()

function preview() {
  if (!qcNode.value) return false
  return handoffPreview('inspection', [{
    ...material, source: operationName(material.operation_node_code), destination: operationName(qcNode.value),
  }], [['用途', '冻结转仓']])
}

function save() {
  if (!qcNode.value) return false
  return submit('post', '/quality/inspections/send-freeze', {
    task_id: material.task_id, balance_id: material.id, quantity: material.quantity, qc_node_code: qcNode.value,
  })
}
</script>

<template>
  <OperationDialog title="冻结转仓" section="送检信息"
    :summary="{
      厂编: formatFactoryCode(material), 物料: material.item_code + ' · ' + material.item_name,
      转仓数量: material.quantity + ' 件', 计划号: material.plan_no,
      已加工工序: material.completed_operation_names.join('、') || '—',
      已加工工艺: material.completed_processes.map(item => item.process_name).join('、') || '—',
    }"
    :disabled="!qcNode" :preview="preview" :submit="save" submit-text="确认发出"
    success-message="送检单已发出" @closed="$emit('close')" @success="$emit('saved')">
    <ElForm label-position="top" @submit.prevent>
      <ElFormItem label="质检工序" required>
        <ElSelect v-model="qcNode" placeholder="选择质检工序">
          <ElOption v-for="(code, name) in inspectionCodes" :key="code" :label="name" :value="code" />
        </ElSelect>
      </ElFormItem>
    </ElForm>
  </OperationDialog>
</template>
