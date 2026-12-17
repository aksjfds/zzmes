<script setup lang="ts" generic="T extends object">
import { computed, shallowRef, watch } from 'vue'
import BaseDialog from './BaseDialog.vue'
import type { DialogProps } from './types'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<DialogProps & {
  rows?: T[]
  rowKey?: keyof T & string
  multiple?: boolean
  loading?: boolean
  emptyText?: string
  disabled?: boolean
}>(), { modelValue: true })
const emit = defineEmits<{ confirm: [rows: T[]] }>()
const selected = shallowRef<T[]>([])
const key = (row: T) => props.rowKey ? row[props.rowKey] : row
const keys = computed(() => new Set(selected.value.map(key)))
watch(() => props.modelValue, () => { selected.value = [] })
watch(() => props.rows, rows => {
  if (!props.multiple && selected.value.length && !rows?.some(row => keys.value.has(key(row)))) {
    selected.value = []
  }
})
function toggle(row: T) {
  if (props.busy || props.loading || props.disabled) return
  if (!props.multiple) selected.value = [row]
  else if (keys.value.has(key(row))) selected.value = selected.value.filter(item => key(item) !== key(row))
  else selected.value = [...selected.value, row]
}
function choose(row: T) {
  if (!props.multiple && !props.busy && !props.loading && !props.disabled) emit('confirm', [row])
}
</script>
<template>
  <BaseDialog v-bind="$attrs" :model-value="modelValue" :title="title" :size="size" :busy="busy" autofocus>
    <slot name="search" />
    <ElTable v-if="rows" v-loading="loading" :data="rows" :row-key="rowKey" :empty-text="emptyText"
      max-height="45vh" @row-click="toggle" @row-dblclick="choose">
      <ElTableColumn width="50">
        <template #default="{ row }">
          <ElCheckbox v-if="multiple" :model-value="keys.has(key(row))" aria-label="选择此行" @click.stop @change="toggle(row)" />
          <input v-else type="radio" aria-label="选择此行" :checked="keys.has(key(row))" @click.stop="toggle(row)" />
        </template>
      </ElTableColumn>
      <slot />
    </ElTable>
    <slot v-else />
    <slot name="pagination" />
    <template #leading><span v-if="multiple" class="count">已选择 {{ selected.length }} 项</span></template>
    <template #footer>
      <ElButton type="primary" :disabled="busy || loading || disabled || (!!rows && !selected.length)" @click="emit('confirm', selected)">确认选择</ElButton>
    </template>
  </BaseDialog>
</template>
<style scoped>
.count { margin-right: auto; }
.el-table { margin: 12px 0; }
.el-table :deep(.el-table__row) { cursor: pointer; }
</style>
