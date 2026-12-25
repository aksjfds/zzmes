import { onActivated, onScopeDispose, ref, shallowRef, watch, type WatchSource } from 'vue'
import { invalidateQueries } from '@/shared/api/queryReuse'
import { useTabRefresh } from './tabQueries'
import { getApiErrorDetail } from '@/shared/api/request'

type Cursor = string | number
type Slice<T> = {
  data: T[]
  total?: number | null
  next_cursor?: string | null
  next_before_no?: string | null
  next_after_id?: number | null
  next_after_edge_id?: number | null
}

export function usePage<T>(
  query: (cursor: Cursor | undefined, pageNumber: number) => Promise<Slice<T>>,
  filters: WatchSource[] = [],
  pageSize = 50,
  tabName?: string,
  options?: { localOnly: boolean },
) {
  const rows = shallowRef<T[]>([])
  const loading = ref(false)
  const error = ref('')
  const current = ref(1)
  const total = ref<number>()
  const knownPages = ref(1)
  const cursors = new Map<number, Cursor>()
  let sequence = 0
  const requestPage = useTabRefresh(tabName, () => { void goTo(current.value, true) })

  async function goTo(number: number, refresh = false): Promise<void> {
    const request = ++sequence
    loading.value = true
    error.value = ''
    try {
      // 有总数时，仅连续前进使用游标。纯游标明细保留各页入口。
      const cursor = total.value == null || (!refresh && number === current.value + 1)
        ? cursors.get(number) : undefined
      const page = await query(cursor, number)
      if (request !== sequence) return
      if (page.total != null) {
        const last = Math.max(1, Math.ceil(page.total / pageSize))
        if (number > last) return goTo(last, true)
        if (cursor != null && !page.data.length) return goTo(number, true)
        cursors.clear()
      }
      const next = page.next_cursor ?? page.next_before_no ?? page.next_after_id ?? page.next_after_edge_id
      if (next != null) cursors.set(number + 1, next)
      else cursors.delete(number + 1)
      knownPages.value = number + (next == null ? 0 : 1)
      current.value = number
      total.value = page.total ?? undefined
      rows.value = page.data
    } catch (cause) {
      if (request === sequence) error.value = getApiErrorDetail(cause)?.message || '加载失败，请重试'
    } finally {
      if (request === sequence) loading.value = false
    }
  }

  watch(filters, () => {
    cursors.clear()
    current.value = knownPages.value = 1
    total.value = undefined
    rows.value = []
    sequence++
    requestPage()
  }, { immediate: true })
  // 展开行保留当前页和进行中的请求。重新展开时仅重试失败的查询。
  onActivated(() => {
    if (!loading.value && error.value) void goTo(current.value, true)
  })
  onScopeDispose(() => { sequence++ })
  function refresh() {
    if (!options?.localOnly) invalidateQueries()
    return goTo(current.value, true)
  }
  return { rows, loading, error, current, total, knownPages, pageSize, goTo, refresh }
}
