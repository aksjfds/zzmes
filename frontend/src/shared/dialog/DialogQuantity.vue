<script setup lang="ts">
import { computed } from 'vue'
import { quantityIssue } from '@/shared/feedback/quantityMessage'

const quantity = defineModel<number>()
const props = withDefaults(defineProps<{ min?: 0 | 1; max?: number; label?: string }>(), {
  min: 1, label: '数量',
})

// 把原值交给表单校验，避免数值框在提交前自动取整或改成上下限。
const issue = computed(() => quantity.value == null ? ''
  : quantityIssue(props.label, quantity.value, props.min, props.max))
</script>

<template>
  <ElInputNumber v-model="quantity" class="dialog-quantity" placeholder="输入数量"
    :aria-invalid="!!issue" :title="issue || undefined" />
</template>

<style scoped>
.dialog-quantity { width: 100%; min-width: 0; }
.dialog-quantity[aria-invalid="true"] :deep(.el-input__wrapper) { box-shadow: 0 0 0 1px var(--erp-danger) inset; }
</style>
