<script setup lang="ts">
import { computed, ref } from 'vue'
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { groups } from './dictionary'

const keyword = ref('')
const selected = ref(groups[0]?.tables[0]?.name)
const filtered = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  return groups.map(group => ({
    ...group, tables: group.tables.filter(table => group.title.includes(term) || table.search.includes(term)),
  })).filter(group => group.tables.length)
})
const matches = computed(() => filtered.value.flatMap(group => group.tables))
const current = computed(() => matches.value.find(table => table.name === selected.value) ?? matches.value[0])
</script>

<template>
  <main class="dictionary">
    <aside class="erp-surface">
      <SearchFilters v-model:search="keyword" placeholder="搜索表名、字段或含义" />
      <nav aria-label="数据库表目录">
        <section v-for="group in filtered" :key="group.title">
          <h2 class="sample-group-title">{{ group.title }}</h2>
          <button v-for="table in group.tables" :key="table.name" :aria-current="current === table"
            @click="selected = table.name">
            {{ table.title }}<small>{{ table.name }}</small>
          </button>
        </section>
      </nav>
      <ElSelect v-if="current" class="mobile" :model-value="current.name" aria-label="选择数据表" @change="selected = $event">
        <ElOptionGroup v-for="group in filtered" :key="group.title" :label="group.title">
          <ElOption v-for="table in group.tables" :key="table.name" :value="table.name" :label="table.title + ' · ' + table.name" />
        </ElOptionGroup>
      </ElSelect>
    </aside>
    <DataTableCard v-if="current" :key="current.name">
      <template #title>{{ current.title }} · {{ current.name }}</template>
      <template #summary><span class="erp-muted">{{ current.fields.length }} 个字段 · 数据字典</span></template>
      <ResizableTable :data="current.fields" width-key="playground.database">
        <ElTableColumn label="字段" min-width="190" class-name="data-reference">
          <template #default="{ row }">{{ row.code }} <ElTag v-if="row.primary" size="small">主键</ElTag></template>
        </ElTableColumn>
        <ElTableColumn prop="description" label="含义" min-width="160" />
        <ElTableColumn prop="type" label="类型" min-width="135" />
        <ElTableColumn prop="length" label="数据库长度" min-width="120" />
        <ElTableColumn v-if="current.fields.some(field => field.limit)" label="工程录入上限" min-width="126">
          <template #default="{ row }">{{ row.limit ?? '—' }}</template>
        </ElTableColumn>
        <ElTableColumn prop="nullable" label="可空" width="78" />
        <ElTableColumn prop="initial" label="默认值 / 生成规则" min-width="170" />
      </ResizableTable>
      <details v-if="current.rules.length">
        <summary>约束、索引与触发器</summary>
        <code v-for="rule in current.rules" :key="rule">{{ rule }}</code>
      </details>
    </DataTableCard>
    <ElEmpty v-else description="没有匹配的数据表" />
  </main>
</template>

<style scoped>
.dictionary { display: grid; grid-template-columns: 280px minmax(0, 1fr); gap: 20px; align-items: start; }
aside { position: sticky; top: 12px; display: flex; flex-direction: column; gap: 8px; padding: 12px; max-height: calc(100dvh - 110px); }
nav { overflow-y: auto; }
button { width: 100%; padding: 8px 12px; border: 0; border-radius: 6px; background: none; color: inherit; text-align: left; cursor: pointer; font-size: 15px; }
button:hover { background: var(--erp-surface-sunken); }
button[aria-current=true] { color: var(--erp-primary); background: var(--erp-primary-soft); font-weight: 600; }
small { display: block; margin-top: 3px; opacity: .8; overflow-wrap: anywhere; }
details { margin-top: 16px; }
summary { cursor: pointer; font-weight: 600; }
code { display: block; padding: 10px; overflow-wrap: anywhere; }
code:nth-child(even) { background: var(--erp-surface-sunken); }
.mobile { display: none; }
@media (max-width: 850px) {
  .dictionary { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  aside { position: static; }
  nav { display: none; }
  .mobile { display: block; }
}
</style>
