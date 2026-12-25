import { isAxiosError } from 'axios'
import { nextTick, provide, ref, shallowRef, watch, type InjectionKey, type ShallowRef } from 'vue'
import { useRouter } from 'vue-router'
import { getApiErrorDetail, service } from '@/shared/api/request'
import { useAuthStore } from '@/app/stores/auth'
import { HANDOFF_LIST_PERMISSIONS } from '@/app/permission/constants'
import { operationName } from '@/features/engineering'
import { departmentNames } from '@/features/organization'
import type { MaterialDocument } from '@/features/inventory'
import { useHandoffActions } from './useHandoffActions'
import { listenForHandoffScans } from '@/features/documents'

export const scannedHandoff: InjectionKey<ShallowRef<MaterialDocument | undefined>> = Symbol('scannedHandoff')

function direction(row: MaterialDocument) {
  const targets = new Set(row.lines.map(line => {
    if (line.target_bin) return line.target_bin
    const code = row.qc_node_code || line.target_operation
    const name = code && operationName(code)
    if (name && name !== '其他工序') return name + '工序'
    return departmentNames[row.to_department_code]
  }).filter(Boolean))
  if (!targets.size) return '请核对单据上的接收方'
  return '请将物料移交到' + [...targets].join('、')
}

function hasOpenDialog() {
  return [...document.querySelectorAll<HTMLElement>('[role="dialog"], [role="alertdialog"]')]
    .some(el => el.getClientRects().length && !el.querySelector('.scan-notice'))
}

export function useHandoffScanner() {
  const auth = useAuthStore()
  const { hasReceiveGrant, canReceive } = useHandoffActions()
  const router = useRouter()
  const pending = shallowRef<MaterialDocument>()
  provide(scannedHandoff, pending)
  const notice = ref('')

  watch(() => auth.user, (user, _, cleanup) => {
    if (user?.role !== 'production' || !user.department_code || user.department_code === 'purchase' || !auth.hasPermission([
      ...HANDOFF_LIST_PERMISSIONS, 'qc:receive', 'qc:history', 'return:receive',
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
      const missing = '未查到可接收的单据，请核对单号和接收方'
      if (!number || number.length > 200) return message('二维码无效，请扫描交接单据上的二维码')
      try {
        const response = await service.get<{ data: MaterialDocument }>('/material-documents/detail', {
          params: { document_no: number, purpose: 'scan' }, signal, handlesForbidden: true,
        })
        if (signal.aborted || hasOpenDialog()) return
        const row = response.data.data
        if (!row || row.no !== number) return message(missing)
        if (row.state === 'cancelled') return message('单据已取消，请联系发料方核对')
        if (row.state === 'confirmed') return message('单据已接收，无需重复扫码')
        if (row.to_department_code !== department) return message(direction(row))
        if (!hasReceiveGrant(row)) return message('当前账号无权接收此类单据，请联系管理员核对权限')
        if (!canReceive(row)) return message(direction(row))
        const path = '/departments/' + encodeURIComponent(department) + '/work-orders'
        const current = router.currentRoute.value
        if (current.path !== path || current.query.view !== 'handoffs') {
          await router.push({ path, query: { view: 'handoffs' } })
          await nextTick()
        }
        if (signal.aborted || hasOpenDialog()) return
        if (router.currentRoute.value.path !== path || router.currentRoute.value.query.view !== 'handoffs') {
          return message('无法打开物料交接，请检查当前账号权限')
        }
        pending.value = row
      } catch (cause) {
        if (signal.aborted) return
        const status = isAxiosError(cause) ? cause.response?.status : undefined
        if (status === 401) return
        if (status === 404) {
          const detail = getApiErrorDetail(cause)
          return message(detail?.code === 'scan_destination' ? detail.message : missing)
        }
        if (status === 403) return message('当前账号无权接收，请核对单据上的接收方')
        message(getApiErrorDetail(cause)?.message || '单据查询失败，请稍后重新扫码')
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
