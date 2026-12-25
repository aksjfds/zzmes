<script setup lang="ts" generic="T = unknown">
import { ref, shallowRef, watch } from 'vue'
import BaseDialog from './BaseDialog.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { getApiErrorDetail } from '@/shared/api/request'
import { useDialogRequest } from './useDialog'
import type { DialogProps } from './types'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<DialogProps & { load?: (signal: AbortSignal) => Promise<T> }>(), {
  modelValue: true, size: 'lg',
})
const start = useDialogRequest()
const data = shallowRef<T>()
const error = ref('')
const loading = ref(false)
async function reload() {
  const signal = start()
  data.value = undefined
  error.value = ''
  if (!props.modelValue || !props.load) {
    loading.value = false
    return
  }
  loading.value = true
  try {
    const result = await props.load(signal)
    if (!signal.aborted) data.value = result
  } catch (cause) {
    if (!signal.aborted) error.value = getApiErrorDetail(cause)?.message || '详情加载失败'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
watch(() => props.modelValue, reload, { immediate: true })
</script>
<template>
  <BaseDialog v-bind="$attrs" :model-value="modelValue" :title="title" :size="size" cancel-text="关闭">
    <ElText v-if="loading" type="info">加载详情中…</ElText>
    <LoadErrorAlert v-if="load" :message="error" :loading="loading" @retry="reload" />
    <slot v-if="!load || data !== undefined" :data="data" />
    <template #leading><slot name="actions" /></template>
  </BaseDialog>
</template>
