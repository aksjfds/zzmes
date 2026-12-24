<script setup lang="ts">
import ProductionDocumentSheet from '../printing/ProductionDocumentSheet.vue'
import type { PrintSheet } from '../printing/sheet'
import { ref, shallowRef, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { showActionError } from '@/shared/feedback/actionMessage'
import BaseDialog from './BaseDialog.vue'
import type { FormProps } from './types'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<FormProps>(), { modelValue: true })
const emit = defineEmits<{ success: [result: unknown] }>()
const base = ref<InstanceType<typeof BaseDialog>>()
const submitting = ref(false)
const completed = ref(false)
const sheet = shallowRef<PrintSheet>()
function edit() { sheet.value = undefined }
watch(() => props.modelValue, edit)
function preview() {
  if (props.busy || submitting.value || props.disabled) return
  const draft = props.preview?.()
  if (draft) sheet.value = draft
  else void base.value?.focusError()
}
watch(() => props.modelValue, open => { if (open) completed.value = false })
watch(() => props.busy, busy => { if (!busy && props.modelValue) void base.value?.focusError() })

async function save() {
  if (completed.value || props.busy || submitting.value || props.disabled || !props.submit) return
  submitting.value = true
  try {
    if (props.validate && !await props.validate()) return
    const result = await props.submit()
    if (result === false) return
    if (props.successMessage) ElMessage.success(props.successMessage)
    completed.value = true
    emit('success', result)
  } catch (cause) {
    showActionError(cause, props.title ? `「${props.title}」提交失败，请刷新核对结果` : '提交失败，请刷新核对结果')
  } finally {
    submitting.value = false
    void base.value?.focusError()
  }
}
</script>

<template>
  <BaseDialog ref="base" v-bind="$attrs" :model-value="modelValue && !completed" :title="sheet?.title || title" :size="sheet ? 'lg' : size"
    :class="{ 'document-dialog': !!sheet }" :back="sheet ? edit : undefined"
    :cancel-text="sheet ? '返回修改' : cancelText" :busy="busy || submitting" autofocus>
    <template v-if="$slots.header" #header><slot name="header" /></template>
    <ProductionDocumentSheet v-if="sheet" :sheet="sheet" />
    <div v-if="props.preview" v-show="!sheet"><slot /></div>
    <slot v-else />
    <template #leading><slot v-if="!sheet" name="leading" /></template>
    <template #footer>
      <ElButton v-if="props.preview && !sheet" type="primary" :disabled="disabled || busy" @click="preview">预览</ElButton>
      <slot v-else name="footer">
        <ElButton v-if="submit" type="primary" :loading="submitting || busy" :disabled="disabled" @click="save">
          {{ submitText || (sheet ? '确认发出' : '保存') }}
        </ElButton>
      </slot>
    </template>
  </BaseDialog>
</template>
