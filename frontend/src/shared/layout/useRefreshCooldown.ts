import { onScopeDispose, ref } from 'vue'

export function useRefreshCooldown() {
  const cooling = ref(false)
  let timer: number | undefined

  function start() {
    if (cooling.value) return false
    cooling.value = true
    timer = window.setTimeout(() => { cooling.value = false }, 5000)
    return true
  }

  onScopeDispose(() => window.clearTimeout(timer))
  return { cooling, start }
}
