<script setup lang="ts">
import { ref, watch } from 'vue'
import FormDialog from './FormDialog.vue'
import type { FormProps } from './types'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<FormProps>(), { modelValue: true, size: 'complex' })
const content = ref<HTMLElement>()

// Measure the natural content height, animate its parent only. Rows animate themselves.
watch(content, (element, _, cleanup) => {
  const frame = element?.parentElement
  if (!element || !frame) return
  const observer = new ResizeObserver(() => {
    const height = element.offsetHeight
    if (!height) return
    const immediate = element.querySelector('.detail-enter-active, .detail-leave-active, .is-error')
    frame.classList.toggle('resize', !!frame.style.height && !immediate)
    frame.style.height = height + 'px'
  })
  observer.observe(element)
  cleanup(() => observer.disconnect())
})
</script>

<template>
  <FormDialog v-bind="{ ...$attrs, ...props }">
    <template v-if="$slots.header" #header><slot name="header" /></template>
    <div class="form-frame">
      <div ref="content" class="complex-form"><slot /></div>
    </div>
    <template v-if="$slots.leading" #leading>
      <div class="form-summary"><slot name="leading" /></div>
    </template>
    <template v-if="$slots.footer" #footer><slot name="footer" /></template>
  </FormDialog>
</template>

<style scoped>
.form-frame { overflow: clip; overflow-clip-margin: 10px; }
@media (prefers-reduced-motion: no-preference) {
  .form-frame.resize { transition: height 280ms ease-in-out; }
}
.complex-form { display: flow-root; counter-reset: form-section; container-type: inline-size; }
.form-summary { align-self: center; margin-right: auto; color: var(--erp-text-secondary); font-size: 14px; }
</style>
