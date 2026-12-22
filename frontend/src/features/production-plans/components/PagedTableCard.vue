<script setup lang="ts">
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import type { usePage } from '../api/usePage'
import PageControls from './PageControls.vue'

defineProps<{ page: ReturnType<typeof usePage<unknown>>; title: string; embedded?: boolean; searchPlaceholder?: string }>()
const search = defineModel<string>('search')
</script>

<template>
  <DataTableCard :embedded="embedded" v-model:search="search" :search-placeholder="searchPlaceholder">
    <template #title>{{ title }}</template>
    <template #actions>
      <slot name="before-refresh" />
      <ElButton :loading="page.loading.value" @click="page.refresh">刷新</ElButton>
      <slot name="actions" />
    </template>
    <template #filters><slot name="filters" /></template>
    <slot />
    <PageControls :page="page" />
  </DataTableCard>
</template>
