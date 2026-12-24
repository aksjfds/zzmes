<script setup lang="ts">
import { ElTable, type TableInstance } from 'element-plus'
import { computed, ref, watch } from 'vue'
import { readColumnWidths, rememberColumnWidth } from './columnWidthPersistence'

const props = defineProps<{ widthKey: string }>()
const table = ref<TableInstance>()
const columns = computed(() => {
  const occurrences = new Map<string, number>()
  return (table.value?.columns ?? []).map(column => {
    // Keep label-based keys compatible with preferences saved by earlier tables.
    const base = column.columnKey || column.label?.replace(/\s+/g, ' ').trim() || column.property || column.type
    const count = (occurrences.get(base) ?? 0) + 1
    occurrences.set(base, count)
    return { column, key: count === 1 ? base : `${base}#${count}` }
  })
})

watch(columns, entries => {
  const widths = readColumnWidths(props.widthKey)
  let changed = false
  for (const { column, key } of entries) {
    // Element Plus disables dragging these two control columns by default.
    if (column.type === 'selection' || column.type === 'expand') column.resizable = true
    const width = Object.hasOwn(widths, key) ? widths[key] : undefined
    if (width === undefined || width < 30 || column.width === width) continue
    column.width = width
    changed = true
  }
  if (changed) table.value?.doLayout()
}, { flush: 'post' })

function saveWidth(newWidth: number, oldWidth: number, column: { id: string }) {
  if (Math.round(newWidth) === Math.round(oldWidth)) return
  const entry = columns.value.find(candidate => candidate.column.id === column.id)
  if (entry) rememberColumnWidth(props.widthKey, entry.key, Math.round(newWidth))
}

defineExpose({ clearSelection: () => table.value?.clearSelection() })
</script>

<template>
  <ElTable
    :key="widthKey"
    ref="table"
    :border="true"
    stripe
    @header-dragend="saveWidth"
  >
    <template v-for="(_, name) in $slots" #[name]="slotProps">
      <slot :name="name" v-bind="slotProps || {}" />
    </template>
  </ElTable>
</template>
