<script setup lang="ts">
import { ref, watch } from 'vue'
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
  <BaseDialog ref="base" v-bind="$attrs" :model-value="modelValue && !completed" :title="title" :size="size"
    :cancel-text="cancelText" :busy="busy || submitting" autofocus>
    <template v-if="$slots.header" #header><slot name="header" /></template>
    <slot />
    <template #leading><slot name="leading" /></template>
    <template #footer>
      <slot name="footer">
        <ElButton v-if="submit" type="primary" :loading="submitting || busy" :disabled="disabled" @click="save">
          {{ submitText || '保存' }}
        </ElButton>
      </slot>
    </template>
  </BaseDialog>
</template>
