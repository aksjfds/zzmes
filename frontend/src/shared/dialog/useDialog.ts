import { onBeforeUnmount } from 'vue'

export function useDialogRequest() {
  let controller: AbortController | undefined
  function abort() {
    controller?.abort()
  }
  onBeforeUnmount(abort)
  return () => {
    abort()
    controller = new AbortController()
    return controller.signal
  }
}
