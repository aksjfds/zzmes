import axios from 'axios'
import { invalidateQueries, reuseQuery } from './queryReuse'
import type { ApiErrorDetail } from './types'

declare module 'axios' {
  interface AxiosRequestConfig {
    readOnly?: boolean
    catalogLookup?: boolean
    dialogLookup?: boolean
    handlesForbidden?: boolean
  }
}

const fieldNames = new Map(Object.entries({
  customer_code: '客户', customer_product_code: '客编', product_code: '厂编', product_name: '品名',
  part_code: '配件厂编', part_name: '配件名称', usage_quantity: '用量', finishing_code: '表面效果编号', finishing_name: '表面效果', version: '版本',
  no: '单号', order_date: '下单日期', delivery_date: '交货日期', upstream_no: '上游单号', note: '备注',
  quantity: '数量', received: '接收数量', accepted: '实收数量', returned: '退货数量',
  passed_quantity: '合格数量', repair_quantity: '返修数量', lost_quantity: '遗失数量', scrap_quantity: '报废数量',
  warehouse_code: '仓位', unit_price: '单价', username: '用户名', password: '密码', name: '名称',
}))

function validationMessage(path: string | undefined, message: string) {
  const label = fieldNames.get(path?.split('.').pop() ?? '')
  if (!label) return message
  if (message === '缺少必填内容' || message === '内容不能为空') return `${label}不能为空`
  if (message === '请求数据格式错误') return `请检查${label}的格式`
  if (/^(数值|内容)/.test(message)) return label + message.slice(2)
  return `${label}，${message}`
}

const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim()
const apiBaseUrl = import.meta.env.PROD
  ? '/api'
  : configuredApiBaseUrl
    || `${window.location.protocol}//${window.location.hostname}:8000`

export const service = axios.create({
  baseURL: apiBaseUrl,
  timeout: import.meta.env.PROD ? 60000 : 10000,
  withCredentials: true,
})

export function getApiErrorDetail(error: unknown): ApiErrorDetail | null {
  if (!axios.isAxiosError(error) || axios.isCancel(error)) return null
  const config = error.config
  const writing = !config?.readOnly && config?.url !== '/login' && config?.url !== '/logout'
    && ['post', 'put', 'patch', 'delete'].includes(config?.method?.toLowerCase() ?? '')
  if (!error.response) {
    const timeout = error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT'
    const reason = timeout ? '请求超时' : '无法连接服务器'
    return {
      code: timeout ? 'request_timeout' : 'network_error',
      message: writing ? `${reason}，请先刷新核对结果，避免重复提交` : `${reason}，请检查网络后重试`,
    }
  }
  const { status, data } = error.response
  const detail = data?.detail
  const code = `http_${status}`
  const uncertain = writing && (status === 408 || status >= 500)
  function explain(message: string) {
    return uncertain ? `${message.replace(/[。，]$/, '')}，请先核对结果，避免重复提交` : message
  }
  if (typeof detail === 'string' && /\p{Script=Han}/u.test(detail)) return { code, message: explain(detail) }
  if (!detail || typeof detail.code !== 'string' || typeof detail.message !== 'string' || !detail.message.trim()) {
    if (status === 408 || status === 504) {
      return { code, message: writing ? explain('请求超时') : '请求超时，请稍后重试' }
    }
    if (status >= 500) return {
      code, message: writing ? explain('服务异常') : '服务暂不可用，请稍后刷新',
    }
    const messages: Record<number, string> = {
      400: '请求未通过，请核对填写内容',
      401: config?.url === '/login' ? '用户名或密码不正确' : '登录已过期，请重新登录',
      403: '没有操作权限，请联系管理员',
      404: '未找到对应记录，请刷新列表',
      409: '数据有冲突，请刷新后核对',
      422: '提交内容不符合要求，请检查必填项和输入格式',
      429: '操作过于频繁，请稍后再试',
    }
    const message = messages[status]
    return message ? { code, message } : null
  }
  const path = typeof detail.path === 'string' ? detail.path : undefined
  return {
    code: detail.code,
    message: detail.code === 'request_validation_failed' ? validationMessage(path, detail.message)
      : explain(detail.message),
    path,
    element_id: typeof detail.element_id === 'string' ? detail.element_id : undefined,
  }
}

let csrfToken: string | undefined

service.interceptors.request.use((config) => {
  const method = config.method?.toUpperCase()

  if (method && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    if (csrfToken) {
      config.headers.set('X-CSRF-Token', csrfToken)
    }
  }

  reuseQuery(config)
  return config
})

service.interceptors.response.use(
  (response) => {
    if (!response.config.readOnly && response.config.method !== 'get') invalidateQueries()
    const responseCsrfToken = response.data?.csrfToken
    if (typeof responseCsrfToken === 'string') {
      csrfToken = responseCsrfToken
    }

    return response
  },
  (error) => {
    const status = error.response?.status

    if (status === 401 || status === 403) invalidateQueries()
    if (status === 401) {
      window.dispatchEvent(new CustomEvent('zzmes:unauthorized'))
    } else if (status === 403 && !error.config?.handlesForbidden) {
      window.dispatchEvent(
        new CustomEvent('zzmes:forbidden', {
          detail: getApiErrorDetail(error),
        }),
      )
    }

    return Promise.reject(error)
  },
)
