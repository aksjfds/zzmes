<script setup lang="ts">
import ComplexFormDialog from './ComplexFormDialog.vue'
import DialogSection from './DialogSection.vue'
import DialogSummary from './DialogSummary.vue'
import type { FormProps } from './types'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<FormProps & {
  summary: Record<string, string | number | null | undefined>
  section: string
}>(), { modelValue: true, size: 'complex' })
</script>

<template>
  <ComplexFormDialog v-bind="$attrs" :model-value="props.modelValue" :title="title" :size="size"
    :preview="preview" :submit="submit" :validate="validate" :busy="busy" :disabled="disabled"
    :submit-text="submitText" :cancel-text="cancelText" :success-message="successMessage">
    <DialogSummary :items="summary" />
    <DialogSection :title="section">
      <template #actions><slot name="actions" /></template>
      <slot />
    </DialogSection>
    <template v-if="$slots.leading" #leading><slot name="leading" /></template>
    <template v-if="$slots.footer" #footer><slot name="footer" /></template>
  </ComplexFormDialog>
</template>
