import axios from 'axios'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/shared/api/request'

// 只收起输入校验提醒，保留网络异常等需要用户核对的消息。
let inputWarning: ReturnType<typeof ElMessage.warning> | undefined

export function clearInputWarning() {
  inputWarning?.close()
  inputWarning = undefined
}

export function warnInput(message: string) {
  clearInputWarning()
  inputWarning = ElMessage.warning({ message, onClose: () => { inputWarning = undefined } })
  return message
}

export function errorMessage(cause: unknown, fallback: string) {
  const detail = getApiErrorDetail(cause)
  if (detail) return detail.message
  if (!axios.isAxiosError(cause) && cause instanceof Error && /\p{Script=Han}/u.test(cause.message)) {
    return cause.message
  }
  return fallback
}

export function showActionError(cause: unknown, fallback: string) {
  if (axios.isCancel(cause)) return ''
  const message = errorMessage(cause, fallback)
  // 会话失效和权限不足由全局监听器提示，登录和退出请求自行反馈。
  const request = axios.isAxiosError(cause) ? cause : undefined
  const status = request?.response?.status
  const sessionExpired = status === 401 && request?.config?.url !== '/login' && request?.config?.url !== '/logout'
  if (!sessionExpired && status !== 403) {
    ElMessage.error({ message, grouping: true, showClose: true })
  }
  return message
}
