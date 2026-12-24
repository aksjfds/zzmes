import axios, { type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'

type Payload = Pick<AxiosResponse, 'data' | 'headers' | 'status' | 'statusText'>
const pending = new Map<string, Promise<Payload>>()
const lookups = new Map<string, { until: number; payload: Payload }>()
const catalogs = new Set([
  '/production-departments/workshops', '/production-departments/process-nodes',
  '/production-departments', '/warehouse-stock/bins', '/stocking-plans/preparation-options',
])
let generation = 0

export function invalidateQueries() {
  generation++
  pending.clear()
  lookups.clear()
}

// 弹窗关闭只取消自己的等待。共享请求继续到完成，快速重开仍可接上。
function subscribe(active: Promise<Payload>, signal: InternalAxiosRequestConfig['signal']) {
  if (!signal) return active
  return new Promise<Payload>((resolve, reject) => {
    const cancel = () => reject(new axios.CanceledError())
    if (signal.aborted) return cancel()
    signal.addEventListener?.('abort', cancel, { once: true })
    active.then(resolve, reject).finally(() => signal.removeEventListener?.('abort', cancel))
  })
}

export function reuseQuery(config: InternalAxiosRequestConfig) {
  const report = config.method === 'post' && config.readOnly && config.dialogLookup
  if ((!report && (config.method !== 'get' || config.data)) || config.cancelToken
    || (config.responseType && config.responseType !== 'json')
    || ['/current_user', '/login-options'].includes(config.url ?? '')) return
  const catalog = config.catalogLookup || catalogs.has(config.url ?? '')
  const cacheable = catalog || config.dialogLookup
  if (config.signal && !cacheable) return

  const transport = axios.getAdapter(config.adapter ?? axios.defaults.adapter!)
  const epoch = generation
  const key = JSON.stringify([config.method, axios.getUri(config), report && config.data,
    config.headers.toJSON(), config.timeout, config.responseType, config.handlesForbidden, config.withCredentials, !!cacheable])
  config.adapter = async request => {
    if (epoch !== generation) return transport(request)
    const saved = lookups.get(key)
    const copy = (payload: Payload) => ({
      ...payload, config: request, data: typeof payload.data === 'object' ? structuredClone(payload.data) : payload.data,
    })
    if (saved && saved.until > Date.now()) {
      lookups.delete(key)
      lookups.set(key, saved)
      return copy(saved.payload)
    }
    let active = pending.get(key)
    if (!active) {
      active = transport({ ...request, signal: undefined }).then(({ data, headers, status, statusText }) => {
        return { data, headers, status, statusText }
      }).finally(() => {
        if (pending.get(key) === active) pending.delete(key)
      })
      pending.set(key, active)
    }
    const payload = await subscribe(active, request.signal)
    // 全部调用方均已取消时，不保存无人接收的响应。
    if (cacheable && !request.signal?.aborted && generation === epoch && payload.status === 200) {
      lookups.delete(key)
      if (lookups.size >= 128) lookups.delete(lookups.keys().next().value!)
      lookups.set(key, { payload, until: catalog ? Date.now() + 60_000 : Infinity })
    }
    return copy(payload)
  }
}
