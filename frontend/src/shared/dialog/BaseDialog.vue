<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { ElButton, ElDialog } from 'element-plus'
import { clearInputWarning } from '@/shared/feedback/actionMessage'
import { dialogWidths, type DialogProps } from './types'
import { useDialogResize } from './useDialogResize'
import { pendingConfirm } from './useConfirm'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<DialogProps & {
  confirmation?: boolean
  back?: () => void
  autofocus?: boolean
}>(), { modelValue: true, size: 'md', cancelText: '取消' })
const dialog = ref<InstanceType<typeof ElDialog>>()
const body = ref<HTMLElement>()
const cancel = ref<InstanceType<typeof ElButton>>()

useDialogResize(body, () => !!props.back)

function beforeClose(done: () => void) {
  if (!props.busy) done()
}

function close() {
  dialog.value?.handleClose()
}

function focusField() {
  if (props.confirmation) {
    cancel.value?.$el.focus({ preventScroll: true })
    return
  }
  if (!props.autofocus || pendingConfirm.value) return
  const root = body.value
  if (!root || root.contains(document.activeElement)) return
  root.querySelector<HTMLElement>('input:not(:disabled):not([readonly]):not([type=hidden]), textarea:not(:disabled):not([readonly])')?.focus()
}

async function focusError() {
  await nextTick()
  const root = body.value
  if (!root) return
  const invalid = root.querySelector<HTMLElement>('.is-error, [aria-invalid=true], .invalid')
    ?? root.querySelector<HTMLElement>('.el-alert--error, .form-error')
  if (!invalid) return
  invalid.scrollIntoView({ block: 'nearest' })
  const field = invalid.matches('input,textarea') ? invalid : invalid.querySelector<HTMLElement>('input,textarea,[tabindex]')
  if (field) field.focus()
  else {
    invalid.tabIndex = -1
    invalid.focus({ preventScroll: true })
  }
}
function checkSubmission(event: Event) {
  if (!props.autofocus) return
  const target = event.target
  if (event.type === 'submit' || (target instanceof Element && target.closest('.el-dialog__footer .el-button--primary'))) {
    clearInputWarning()
    void nextTick(() => focusError())
  }
}
defineExpose({ close, focusError })
</script>

<template>
  <ElDialog v-bind="$attrs" ref="dialog" :model-value="modelValue" :title="title" :width="dialogWidths[size]"
    append-to-body align-center destroy-on-close :before-close="beforeClose"
    :close-on-click-modal="!busy" :close-on-press-escape="!busy" :show-close="!busy" @opened="focusField" @close="clearInputWarning"
    @click.capture="checkSubmission" @submit.capture="checkSubmission">
    <template v-if="$slots.header" #header><slot name="header" /></template>
    <div ref="body" class="dialog-content" @input.capture="clearInputWarning" @change.capture="clearInputWarning" :aria-busy="busy" :inert="busy">
      <slot />
    </div>
    <template #footer>
      <slot name="leading" />
      <ElButton ref="cancel" :disabled="busy" @click="back ? back() : close()">{{ cancelText }}</ElButton>
      <slot name="footer" />
    </template>
  </ElDialog>
</template>

<style scoped>
.dialog-content { min-width: 0; }
:global(.el-dialog__body:has(> .dialog-content)) { flex: 1 1 auto; }
</style>
