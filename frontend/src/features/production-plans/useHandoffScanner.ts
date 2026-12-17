import { isAxiosError } from 'axios'
import { nextTick, provide, ref, shallowRef, watch, type InjectionKey, type ShallowRef } from 'vue'
import { useRouter } from 'vue-router'
import { service } from '@/api/request'
import { useAuthStore } from '@/stores/auth'
import { HANDOFF_LIST_PERMISSIONS } from '@/permission/constants'
import type { MaterialDocument } from './api/materials'
import { listenForHandoffScans } from './handoffScanInput'

export const scannedHandoff: InjectionKey<ShallowRef<MaterialDocument | undefined>> = Symbol('scannedHandoff')

function hasOpenDialog() {
  return [...document.querySelectorAll<HTMLElement>('[role="dialog"], [role="alertdialog"]')]
    .some(el => el.getClientRects().length && !el.querySelector('.scan-notice'))
}

export function useHandoffScanner() {
  const auth = useAuthStore()
  const router = useRouter()
  const pending = shallowRef<MaterialDocument>()
  provide(scannedHandoff, pending)
  const notice = ref('')

  watch(() => auth.user, (user, _, cleanup) => {
    if (user?.role !== 'production' || !user.department_code || !auth.hasPermission([
      ...HANDOFF_LIST_PERMISSIONS, 'qc:receive', 'qc:history', 'transfer:confirm', 'repair:receive',
    ])) return
    const department = user.department_code
    let request: AbortController | undefined
    let timeout: number | undefined
    function message(text: string) {
      window.clearTimeout(timeout)
      notice.value = text
      timeout = window.setTimeout(() => { notice.value = '' }, 3000)
    }

    const stop = listenForHandoffScans(async number => {
      if (hasOpenDialog()) return
      request?.abort()
      const controller = new AbortController()
      request = controller
      const { signal } = controller
      notice.value = ''
      const missing = '未找到对应的交接单据'
      if (!number || number.length > 200) return message(missing)
      try {
        const response = await service.get<{ data: MaterialDocument }>('/material-documents/detail', {
          params: { document_no: number, purpose: 'scan' }, signal,
        })
        if (signal.aborted || hasOpenDialog()) return
        const row = response.data.data
        if (!row || row.no !== number || row.to_department_code !== department || !row.sent_at) return message(missing)
        const path = '/departments/' + encodeURIComponent(department) + '/work-orders'
        const current = router.currentRoute.value
        if (current.path !== path || current.query.view !== 'handoffs') {
          await router.push({ path, query: { view: 'handoffs' } })
          await nextTick()
        }
        if (signal.aborted || hasOpenDialog()) return
        if (router.currentRoute.value.path !== path || router.currentRoute.value.query.view !== 'handoffs') {
          return message('无法打开物料交接')
        }
        pending.value = row
      } catch (cause) {
        if (signal.aborted) return
        const status = isAxiosError(cause) ? cause.response?.status : undefined
        if (status === 401) return
        message(status === 404 || status === 403 ? missing : '单据查询失败，请重新扫码')
      }
    })
    cleanup(() => {
      stop()
      request?.abort()
      window.clearTimeout(timeout)
      notice.value = ''
      pending.value = undefined
    })
  }, { immediate: true })
  return notice
}
