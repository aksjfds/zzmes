import { hasInjectionContext, inject, type InjectionKey } from 'vue'
import axios from 'axios'
import { service } from './request'

// 内网 HTTP 页面也能使用 getRandomValues，按 UUID v4 设置版本和变体位。
function createRequestId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6]! & 0x0f) | 0x40
  bytes[8] = (bytes[8]! & 0x3f) | 0x80
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('')
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join('-')
}

// 提交时记录所属页面，成功后才通知该页面的其他视图。
export const commandObserver: InjectionKey<() => () => void> = Symbol('command observer')

// 每个表单独立保留尚未确认结果的请求，防止超时重试重复记账。
export function useCommand() {
  const observe = hasInjectionContext() ? inject(commandObserver, null) : null
  const pending = new Map<string, string>()
  return async function submit<T>(method: 'post' | 'put', url: string, data: unknown, params?: object): Promise<T> {
    const committed = observe?.()
    const signature = JSON.stringify([method, url, params, data])
    const key = pending.get(signature) ?? createRequestId()
    pending.set(signature, key)
    try {
      const response = await service.request<T>({ method, url, params, data, headers: { 'Idempotency-Key': key } })
      pending.delete(signature)
      committed?.()
      return response.data
    } catch (error) {
      if (axios.isAxiosError(error) && error.response && error.response.status < 500) pending.delete(signature)
      throw error
    }
  }
}
