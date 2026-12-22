<script setup lang="ts" generic="T extends { key: number }">
import { computed } from 'vue'
import DialogDetailCard from './DialogDetailCard.vue'

const props = defineProps<{ lines: T[]; removable: boolean; invalidKey?: number }>()
defineEmits<{ remove: [index: number] }>()

// Keep persisted and submitted line order intact. Only newly appended rows display first.
const initial = new Set(props.lines.map(line => line.key))
const displayed = computed(() => {
  const rows = props.lines.map((line, index) => ({ line, index }))
  return [...rows.filter(row => !initial.has(row.line.key)).reverse(), ...rows.filter(row => initial.has(row.line.key))]
})

function lineLabel(key: number) {
  const position = displayed.value.findIndex(row => row.line.key === key)
  return position < 0 ? '' : `明细 ${String(position + 1).padStart(2, '0')}，`
}
defineExpose({ lineLabel })

function reveal(element: Element) {
  if (element.previousElementSibling) return
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  element.scrollIntoView({ block: 'nearest', behavior: reduced ? 'instant' : 'smooth' })
}
function disable(element: Element) { element.setAttribute('inert', '') }
</script>

<template>
  <TransitionGroup tag="div" name="detail" @after-enter="reveal" @before-leave="disable">
    <DialogDetailCard v-for="({ line, index }, position) in displayed" :key="line.key"
      :index="position" :data-line="line.key" :removable="removable" :class="{ invalid: invalidKey === line.key }"
      @remove="$emit('remove', index)">
      <slot :line="line" :index="index" />
    </DialogDetailCard>
  </TransitionGroup>
</template>
