import { onScopeDispose, shallowRef } from 'vue'
import type { ConfirmOptions } from './types'

export const pendingConfirm = shallowRef<{
  owner: symbol
  options: ConfirmOptions
  resolve: (confirmed: boolean) => void
}>()

export function useConfirm() {
  const owner = Symbol()
  onScopeDispose(() => {
    const request = pendingConfirm.value
    if (request?.owner !== owner) return
    pendingConfirm.value = undefined
    request.resolve(false)
  })
  return (options: ConfirmOptions): Promise<boolean> => {
    if (pendingConfirm.value) return Promise.resolve(false)
    return new Promise(resolve => { pendingConfirm.value = { owner, options, resolve } })
  }
}

export function useDiscardConfirm() {
  const confirm = useConfirm()
  return () => confirm({
    title: '放弃修改？', message: '关闭将丢失未保存的修改。',
    type: 'danger', cancelText: '继续编辑', confirmText: '放弃修改',
  })
}
