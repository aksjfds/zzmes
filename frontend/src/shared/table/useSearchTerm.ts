import { ref, watch, type WatchSource } from 'vue'

// 本地过滤仍用输入原值。远程查询只在停止输入后触发，清空立即生效。
export function useSearchTerm(source: WatchSource<string>) {
  const term = ref('')
  watch(source, (value, previous, cleanup) => {
    const text = value.trim()
    if (previous === undefined || !text) {
      term.value = text
      return
    }
    const timer = window.setTimeout(() => { term.value = text }, 300)
    cleanup(() => window.clearTimeout(timer))
  }, { immediate: true, flush: 'sync' })
  return term
}
