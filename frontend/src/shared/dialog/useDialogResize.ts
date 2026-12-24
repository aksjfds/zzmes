import { nextTick, watch, type Ref } from 'vue'
import { useMotion } from '../motion/useMotion'

const timing = { duration: 280, easing: 'cubic-bezier(.35,.1,.25,1)' }

function size(dialog: HTMLElement) {
  return { width: dialog.offsetWidth + 'px', height: dialog.offsetHeight + 'px' }
}

export function useDialogResize(content: Ref<HTMLElement | undefined>, preview: () => boolean) {
  const { play, cancelAll, reducedMotion } = useMotion()

  watch(content, (element, _, cleanup) => {
    const dialog = element?.closest<HTMLElement>('.el-dialog')
    const body = element?.parentElement
    if (!dialog || !element || !body) return
    let previous = size(dialog)
    let wasPreview = preview()
    let animation: Animation | undefined

    function resize(switching = false) {
      if (!dialog || !element || !dialog.offsetWidth) return
      // 明细卡片本身逐帧展开和收起，避免再对每一帧做补间。
      const details = element.querySelector('.detail-enter-active, .detail-leave-active')
      if (!switching && animation?.playState === 'running' && !details) return
      const current = size(dialog)
      if (!switching && current.width === previous.width && current.height === previous.height) return
      const from = animation?.playState === 'running' ? current : previous
      cancelAll()
      previous = size(dialog)
      if (details || reducedMotion.value || from.width === '0px') return
      const width = element.offsetWidth + 'px'
      if (from.width !== previous.width || from.height !== previous.height) {
        animation = play(dialog, [from, previous], timing)
      }
      if (switching) {
        play(element, [
          { width, opacity: 0, transform: 'translateY(6px)' },
          { width, opacity: 1, transform: 'translateY(0)' },
        ], { duration: 240, delay: 40 })
      }
    }

    // 观察实际弹窗，覆盖异步内容、校验信息、页脚及步骤变化。
    const observer = new ResizeObserver(() => resize())
    observer.observe(dialog)
    // Vue 插入或移除字段时，在下一帧前锁定起始尺寸。纯排版变化由上面的观察器处理。
    const changes = new MutationObserver(() => {
      if (preview() === wasPreview) resize()
    })
    changes.observe(element, { childList: true, subtree: true })
    changes.observe(dialog, { attributes: true, attributeFilter: ['style'] })
    const stop = watch(preview, async value => {
      await nextTick()
      wasPreview = value
      body.scrollTo(0, 0)
      resize(true)
    }, { flush: 'post' })
    cleanup(() => {
      stop()
      observer.disconnect()
      changes.disconnect()
      cancelAll()
    })
  }, { flush: 'post' })
}
