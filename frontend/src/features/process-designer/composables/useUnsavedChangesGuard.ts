import { onBeforeUnmount, onMounted, type ComputedRef } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { useConfirm } from '@/shared/dialog'

export function useUnsavedChangesGuard(isDirty: ComputedRef<boolean>, isSaving: ComputedRef<boolean>) {
  const confirm = useConfirm()
  function handleBeforeUnload(event: BeforeUnloadEvent) {
    if (!isDirty.value && !isSaving.value) return
    event.preventDefault()
    event.returnValue = ''
  }

  async function confirmLeave() {
    if (isSaving.value) return false
    if (!isDirty.value) return true
    return confirm({
      title: '未保存修改', message: '修改未保存，确认离开？',
      type: 'danger', confirmText: '离开', cancelText: '继续编辑',
    })
  }
  onBeforeRouteLeave(confirmLeave)
  onBeforeRouteUpdate(confirmLeave)

  onMounted(() => window.addEventListener('beforeunload', handleBeforeUnload))
  onBeforeUnmount(() => window.removeEventListener('beforeunload', handleBeforeUnload))
}
