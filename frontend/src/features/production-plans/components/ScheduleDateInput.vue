<script setup lang="ts">
const props = defineProps<{ modelValue: string | null; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: string | null] }>()
let wheelDelta = 0
function adjust(days: number) {
  if (props.disabled || !props.modelValue) return
  const date = new Date(`${props.modelValue}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  if (Number.isFinite(date.getTime()) && date.getUTCFullYear() >= 1 && date.getUTCFullYear() <= 9999) {
    emit('update:modelValue', date.toISOString().slice(0, 10))
  }
}
function onWheel(event: WheelEvent) {
  if (props.disabled || !props.modelValue || !event.deltaY || event.ctrlKey || event.shiftKey || Math.abs(event.deltaX) > Math.abs(event.deltaY)) return
  event.preventDefault()
  event.stopPropagation()
  wheelDelta += event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 100 : 1)
  if (Math.abs(wheelDelta) < 40) return
  adjust(Math.sign(wheelDelta))
  wheelDelta = 0
}
</script>
<template>
  <div class="schedule-date-input" @wheel="onWheel">
    <ElDatePicker :model-value="modelValue" type="date" value-format="YYYY-MM-DD" format="YYYY-MM-DD" placeholder="交料日期" :disabled="disabled" aria-label="交料日期，滚轮可调" @update:model-value="emit('update:modelValue', $event || null)" />
  </div>
</template>
<style scoped>
.schedule-date-input { display: inline-flex; align-items: center; }
.schedule-date-input :deep(.el-date-editor) { width: 156px; }
</style>
