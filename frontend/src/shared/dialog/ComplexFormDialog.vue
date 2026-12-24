<script setup lang="ts">
import FormDialog from './FormDialog.vue'
import type { FormProps } from './types'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<FormProps>(), { modelValue: true, size: 'complex' })
</script>

<template>
  <FormDialog v-bind="{ ...$attrs, ...props }">
    <template v-if="$slots.header" #header><slot name="header" /></template>
    <div class="complex-form"><slot /></div>
    <template v-if="$slots.leading" #leading>
      <div class="form-summary"><slot name="leading" /></div>
    </template>
    <template v-if="$slots.footer" #footer><slot name="footer" /></template>
  </FormDialog>
</template>

<style scoped>
.complex-form { display: flow-root; counter-reset: form-section; container-type: inline-size; }
.form-summary { align-self: center; margin-right: auto; color: var(--erp-text-secondary); font-size: 14px; }
</style>
