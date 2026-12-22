<script setup lang="ts">
import SearchFilters from './SearchFilters.vue'

defineProps<{ embedded?: boolean; search?: string; searchPlaceholder?: string; searchLoading?: boolean; searchDisabled?: boolean; searchMaxlength?: number }>()
defineEmits<{ 'update:search': [value: string]; search: []; 'reset-search': [] }>()
</script>

<template>
  <section class="data-table-card" :class="{ 'is-embedded': embedded, 'card-motion': !embedded }">
    <header v-if="$slots.title || $slots.actions" class="data-table-card__header">
      <div class="data-table-card__heading"><h2 v-if="$slots.title"><slot name="title" /></h2><slot name="summary" /></div>
      <div v-if="$slots.actions" class="data-table-card__actions"><slot name="actions" /></div>
    </header>
    <slot name="before-filters" />
    <SearchFilters v-if="search !== undefined" :search="search" :placeholder="searchPlaceholder"
      :maxlength="searchMaxlength" :disabled="searchDisabled" @update:search="$emit('update:search', $event)">
      <slot name="filters" />
    </SearchFilters>
    <slot v-else name="filters" />
    <div class="data-table-card__body"><slot /></div>
  </section>
</template>

<style scoped>
.data-table-card { min-width: 0; padding: 24px; border: 1px solid var(--erp-border); border-radius: 12px; background: var(--erp-surface); }
.data-table-card__header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 24px; }
.data-table-card__heading { min-width: 0; }
h2 { margin: 0; color: var(--erp-text); font-size: 20px; font-weight: 700; line-height: 1.4; }
.data-table-card__actions { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 8px; }
.data-table-card__actions :deep(.el-button) { margin: 0; }
.data-table-card__heading :deep(.result-count) { color: var(--erp-text-secondary); font-size: 13px; }
.data-table-card__body { min-width: 0; }
.data-table-card__body :deep(.el-table .cell) { padding-inline: 10px; line-height: 1.5; }
.data-table-card__body :deep(.el-table__cell) { padding-block: 8px; }
.data-table-card__body > :deep(.el-pagination) { margin-top: 20px; max-width: 100%; overflow-x: auto; }
.data-table-card.is-embedded { padding: 0; border: 0; border-radius: 0; background: transparent; }
@media (max-width: 760px) { .data-table-card { padding: 16px; }.data-table-card.is-embedded { padding: 0; } }
</style>
