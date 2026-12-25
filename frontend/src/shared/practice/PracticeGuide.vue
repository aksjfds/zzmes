<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useZIndex } from 'element-plus'

const props = defineProps<{
  title: string
  steps: { target: string; text: string; selector?: string }[]
  index: number
  hint?: string
  result?: string
}>()
defineEmits<{ exit: []; restart: [] }>()
const layer = useZIndex().nextZIndex()
const ring = ref<HTMLElement>()
const above = ref(false)
let frame = 0
let previous = ''
let current: HTMLElement | null = null

// 表单、下拉框和操作栏可能挂载在不同的 Teleport 下，弹窗尺寸动画期间也要跟随。
function locate() {
  if (props.result) {
    if (ring.value) ring.value.hidden = true
    return
  }
  const step = props.steps[props.index]
  const target = step && document.querySelector<HTMLElement>(step.selector ?? '[data-practice="' + step.target + '"]')
  if (target && target !== current) {
    current = target
    target.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }
  const box = target?.getBoundingClientRect()
  if (ring.value) {
    ring.value.hidden = !box?.width
    if (box?.width) {
      const key = [box.left, box.top, box.width, box.height].join(',')
      if (key !== previous) {
        previous = key
        above.value = box.top + box.height / 2 > innerHeight / 2
        Object.assign(ring.value.style, {
          left: box.left - 5 + 'px', top: box.top - 5 + 'px',
          width: box.width + 10 + 'px', height: box.height + 10 + 'px',
        })
      }
    }
  }
  frame = requestAnimationFrame(locate)
}
watch(() => props.index, () => { current = null; previous = '' })
watch(() => props.result, result => {
  if (!result) {
    cancelAnimationFrame(frame)
    locate()
  }
})
onMounted(locate)
onUnmounted(() => cancelAnimationFrame(frame))
</script>

<template>
  <Teleport to="body">
    <section class="practice" role="dialog" aria-modal="true" :aria-label="title + '模拟练习'" :style="{ zIndex: layer }">
      <slot />
    </section>
    <div ref="ring" hidden class="practice-ring" />
    <aside class="coach" :class="{ above: above && !result }">
      <div class="coach-head">
        <ElTag :type="result ? 'success' : 'primary'">{{ result ? '练习完成' : '模拟练习中' }}</ElTag>
        <strong>{{ title }}</strong>
        <span v-if="!result">{{ index + 1 }} / {{ steps.length }}</span>
        <ElButton link type="primary" @click="$emit('restart')">{{ result ? '再练一次' : '重来' }}</ElButton>
        <ElButton link @click="$emit('exit')">{{ result ? '完成' : '退出练习' }}</ElButton>
      </div>
      <div aria-live="polite">{{ result || hint || steps[index]?.text }}</div>
    </aside>
  </Teleport>
</template>

<style scoped>
.practice { position: fixed; inset: 0; overflow: auto; overscroll-behavior: contain; padding: clamp(12px, 3vw, 48px) clamp(12px, 4vw, 64px) 150px; background: var(--el-bg-color-page); }
.practice-ring { position: fixed; pointer-events: none; z-index: 10000; border: 2px solid var(--erp-primary); border-radius: 9px; box-shadow: 0 0 0 3px var(--erp-primary-soft), 0 0 0 200vmax rgb(15 32 48 / 13%); }
.coach { position: fixed; z-index: 10001; bottom: 16px; left: 50%; transform: translateX(-50%); width: min(480px, calc(100% - 16px)); padding: 14px 18px; border: 1px solid var(--erp-border); border-radius: 14px; background: var(--erp-surface); color: var(--erp-text); box-shadow: var(--el-box-shadow); font-size: 14px; line-height: 1.6; }
.coach.above { top: 16px; bottom: auto; }
.coach-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; font-size: 13px; }
.coach-head .el-button { margin-left: auto; }
.coach-head .el-button + .el-button { margin-left: 4px; }
@media (max-width: 480px) { .coach { padding: 10px; } .coach-head { gap: 4px; } }
</style>
