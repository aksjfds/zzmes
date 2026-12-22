<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { showActionError } from '@/shared/feedback/actionMessage'
import BaseDialog from './BaseDialog.vue'
import { pendingConfirm } from './useConfirm'

const busy = ref(false)
const confirmed = ref(false)
const error = ref('')

watch(pendingConfirm, () => {
  busy.value = false
  confirmed.value = false
  error.value = ''
}, { flush: 'sync' })

async function submit() {
  const request = pendingConfirm.value
  if (!request || busy.value || confirmed.value) return
  const { options } = request
  busy.value = true
  error.value = ''
  try {
    const result = await options.submit?.()
    if (result === false || pendingConfirm.value !== request) return
    confirmed.value = true
    if (options.successMessage) ElMessage.success(options.successMessage)
  } catch (cause) {
    if (pendingConfirm.value === request) error.value = showActionError(cause, `「${options.title}」未完成，请刷新核对结果`)
  } finally {
    if (pendingConfirm.value === request) busy.value = false
  }
}

function finish() {
  const request = pendingConfirm.value
  request?.resolve(confirmed.value)
  pendingConfirm.value = undefined
}
</script>
<template>
  <BaseDialog v-if="pendingConfirm" :key="pendingConfirm.owner" confirmation size="xs" :model-value="!confirmed"
    :title="pendingConfirm.options.title" :busy="busy" :cancel-text="pendingConfirm.options.cancelText"
    @closed="finish">
    <strong>{{ pendingConfirm.options.message }}</strong>
    <p v-if="pendingConfirm.options.description">{{ pendingConfirm.options.description }}</p>
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer>
      <ElButton :type="pendingConfirm.options.type === 'info' ? 'primary' : pendingConfirm.options.type || 'warning'"
        :loading="busy" @keydown.enter.prevent @click="submit">{{ pendingConfirm.options.confirmText || '确认' }}</ElButton>
    </template>
  </BaseDialog>
</template>
