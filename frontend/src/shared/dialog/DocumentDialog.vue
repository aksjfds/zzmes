<script setup lang="ts">
import FormDialog from './FormDialog.vue'
import type { FormProps } from './types'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<Omit<FormProps, 'size'>>(), { modelValue: true, cancelText: '关闭' })
</script>

<template>
  <FormDialog v-bind="{ ...$attrs, ...props }" class="document-dialog" size="lg">
    <article class="document-page"><slot /></article>
    <div v-if="$slots.operation" class="document-operation"><slot name="operation" /></div>
    <template v-if="$slots.leading" #leading><slot name="leading" /></template>
    <template v-if="$slots.footer" #footer><slot name="footer" /></template>
  </FormDialog>
</template>

<style scoped>
@media screen {
  :global(.el-dialog.document-dialog) { height: 720px; }
}
.document-page { color: #111; }
.document-operation { margin-top: 20px; container-type: inline-size; }
</style>
