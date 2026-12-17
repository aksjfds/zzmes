<script setup lang="ts">
import { computed } from 'vue'
import { qrModules } from './qrCode'

const props = defineProps<{ text: string }>()
const quietZone = 4
const code = computed(() => {
  const { size, cells } = qrModules(props.text)
  const runs = []
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      if (!cells[y * size + x]) continue
      const start = x
      while (x + 1 < size && cells[y * size + x + 1]) x++
      const width = x - start + 1
      runs.push(`M${start + quietZone} ${y + quietZone}h${width}v1h-${width}z`)
    }
  }
  return { path: runs.join(''), edge: size + quietZone * 2 }
})
</script>

<template>
  <svg :viewBox="`0 0 ${code.edge} ${code.edge}`" role="img" aria-label="扫描打开单据" shape-rendering="crispEdges">
    <rect :width="code.edge" :height="code.edge" fill="#fff" />
    <path :d="code.path" fill="#000" />
  </svg>
</template>
