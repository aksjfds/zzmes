import axios from 'axios'
import type { ApiErrorDetail } from './types'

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
  if (!axios.isAxiosError(error)) return null
  if (!error.response) {
    return {
      code: error.code === 'ECONNABORTED' ? 'request_timeout' : 'network_error',
      message: error.code === 'ECONNABORTED'
        ? '请求超时，请稍后核对结果'
        : '无法连接服务，请检查网络或服务状态',
    }
  }
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') {
    return {
      code: `http_${error.response?.status || 'error'}`,
      message: detail,
    }
  }
  if (!detail || typeof detail !== 'object') return null
  if (typeof detail.code !== 'string' || typeof detail.message !== 'string') return null
  return {
    code: detail.code,
    message: detail.message,
    path: typeof detail.path === 'string' ? detail.path : undefined,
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

  return config
})

service.interceptors.response.use(
  (response) => {
    const responseCsrfToken = response.data?.csrfToken
    if (typeof responseCsrfToken === 'string') {
      csrfToken = responseCsrfToken
    }

    return response
  },
  (error) => {
    const status = error.response?.status

    if (status === 401) {
      window.dispatchEvent(new CustomEvent('zzerp:unauthorized'))
    } else if (status === 403) {
      window.dispatchEvent(
        new CustomEvent('zzerp:forbidden', {
          detail: error.response?.data?.detail,
        }),
      )
    }

    return Promise.reject(error)
  },
)
