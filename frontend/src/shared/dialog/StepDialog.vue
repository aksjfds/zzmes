<script setup lang="ts">
import FormDialog from './FormDialog.vue'
import type { DialogProps } from './types'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<DialogProps & {
  step: string
  backText?: string
}>(), { modelValue: true })
defineEmits<{ back: [] }>()
</script>

<template>
  <FormDialog v-bind="$attrs" :model-value="props.modelValue" :title="title" :size="size" :busy="busy"
    :cancel-text="cancelText">
    <template #header>
      <ElButton v-if="backText" link :disabled="busy" :aria-label="backText" @click="$emit('back')">←</ElButton>
      <span class="el-dialog__title">{{ title }}</span>
    </template>
    <slot :name="step"><slot /></slot>
    <template #leading><slot name="leading" /></template>
    <template #footer>
      <ElButton v-if="backText" :disabled="busy" @click="$emit('back')">{{ backText }}</ElButton>
      <slot name="footer" />
    </template>
  </FormDialog>
</template>
