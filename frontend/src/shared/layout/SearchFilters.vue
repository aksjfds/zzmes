<script setup lang="ts">
defineProps<{ search?: string; placeholder?: string; maxlength?: number }>()
defineEmits<{ 'update:search': [value: string]; submit: [event: Event] }>()
</script>

<template>
  <ElForm class="search-filters" label-position="top" role="search" @submit.prevent="$emit('submit', $event)">
    <ElInput v-if="search !== undefined" :model-value="search" class="search-keyword" @update:model-value="$emit('update:search', $event)" clearable
      :placeholder="placeholder" :aria-label="placeholder || '搜索'" :maxlength="maxlength ?? 200" />
    <slot />
  </ElForm>
</template>

<style scoped>
.search-filters {
  --filter-height: max(40px, var(--el-component-size));
  margin-bottom: 16px;
  container-type: inline-size;
}
.search-filters,
.search-filters :deep(.filter-row) {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.search-filters :deep(.filter-row) { flex: 1 0 100%; }
.search-filters :deep(.el-form-item),
.search-filters :deep(.el-input),
.search-filters :deep(.el-select),
.search-filters :deep(.el-date-editor) { flex: 0 1 180px; min-width: 0; max-width: 100%; margin: 0; }
.search-filters :deep(.search-keyword) { flex-basis: 380px; }
.search-filters :deep(.el-date-editor--daterange) { flex-basis: 300px; }
.search-filters :deep(.el-form-item__content),
.search-filters :deep(.el-range-input) { min-width: 0; }
.search-filters :deep(.el-input__wrapper),
.search-filters :deep(.el-select__wrapper),
.search-filters :deep(.el-range-editor),
.search-filters :deep(.el-button) { min-height: var(--filter-height); }
.search-filters :deep(.el-button) { margin: 0; }
.search-filters :deep(.search-actions) { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-left: auto; }
@container (max-width: 600px) {
  .search-filters :deep(.search-keyword),
  .search-filters :deep(.el-date-editor--daterange) { flex-basis: 100%; }
  .search-filters :deep(.el-form-item),
  .search-filters :deep(.el-select),
  .search-filters :deep(.el-input:not(.search-keyword)) { flex: 1 1 150px; }
  .search-filters :deep(.search-actions) { margin-left: 0; }
}
</style>
