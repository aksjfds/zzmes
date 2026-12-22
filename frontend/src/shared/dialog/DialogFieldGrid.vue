<script setup lang="ts">
withDefaults(defineProps<{ columns?: 1 | 2 | 3 }>(), { columns: 2 })
</script>

<template>
  <div class="field-grid" :style="{ '--field-columns': columns }"><slot /></div>
</template>

<style scoped>
.field-grid { display: grid; grid-template-columns: repeat(var(--field-columns), minmax(0, 1fr)); gap: 16px; }
.field-grid + .field-grid { margin-top: 16px; }
.field-grid :deep(.el-form-item) { min-width: 0; margin-bottom: 0; }
.field-grid :deep(.el-form-item.is-error) { margin-bottom: 16px; }
.field-grid :deep(.el-form-item__label) { margin-bottom: 6px; font-weight: 500; }
.field-grid :deep(.el-select),
.field-grid :deep(.el-input-number),
.field-grid :deep(.el-date-editor) { width: 100%; min-width: 0; }
.field-grid :slotted(.full-width) { grid-column: 1 / -1; }
@container (max-width: 580px) {
  .field-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
