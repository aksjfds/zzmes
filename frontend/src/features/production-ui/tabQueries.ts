import { inject, provide, reactive, watch, type InjectionKey, type Ref } from 'vue'
import { commandObserver } from '@/shared/api/command'

// 当前页自行处理提交结果。其他受影响的页签下次显示时只刷新一次。
const progress = ['progress', 'orders', 'stocking', 'schedule', 'reports']
const flow = [...progress, 'dispatch', 'materials', 'handoffs', 'requests']
const affected: Record<string, string[]> = {
  progress: ['schedule', 'reports', 'stocking', 'orders'],
  schedule: flow,
  dispatch: [...progress, 'materials', 'handoffs'],
  materials: [...progress, 'dispatch', 'handoffs', 'requests'],
  requests: ['materials', 'handoffs', 'schedule'],
  handoffs: flow,
  ledger: flow,
}

type Workspace = { active: Ref<string>; versions: Map<string, number> }
const workspace: InjectionKey<Workspace> = Symbol('workspace pages')

export function provideTabQueries(active: Ref<string>) {
  const versions = reactive(new Map<string, number>())
  provide(workspace, { active, versions })
  provide(commandObserver, () => {
    const source = active.value
    return () => {
      for (const name of [...(affected[source] ?? []), 'ledger']) {
        if (name !== source) versions.set(name, (versions.get(name) ?? 0) + 1)
      }
    }
  })
}

export function useTabRefresh(name: string | undefined, refresh: () => void) {
  const context = name && inject(workspace, null)
  if (!context) return refresh
  const { active, versions } = context
  let loaded = versions.get(name)
  let pending = false
  const request = () => {
    pending = active.value !== name
    if (pending) return
    loaded = versions.get(name)
    refresh()
  }
  watch([active, () => versions.get(name)], ([current, version]) => {
    if (current === name && (pending || loaded !== version)) request()
  }, { flush: 'post' })
  return request
}
