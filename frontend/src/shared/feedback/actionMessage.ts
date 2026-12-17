import axios from 'axios'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/api/request'

// 同一段提示也供表单保留，方便用户对照修正。
export function warnInput(message: string) {
  ElMessage.warning({ message, grouping: true })
  return message
}

export function showActionError(cause: unknown, fallback: string) {
  const message = getApiErrorDetail(cause)?.message || fallback
  // 会话失效和权限不足由全局监听器提示，登录和退出请求自行反馈。
  const request = axios.isAxiosError(cause) ? cause : undefined
  const status = request?.response?.status
  const sessionExpired = status === 401 && request?.config?.url !== '/login' && request?.config?.url !== '/logout'
  if (!axios.isCancel(cause) && !sessionExpired && status !== 403) {
    ElMessage.error({ message, grouping: true, showClose: true })
  }
  return message
}
