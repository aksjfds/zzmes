<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const PrintSamples = defineAsyncComponent(() => import('@/features/production-plans/views/PrintSamplesView.vue'))
const TableSamples = defineAsyncComponent(() => import('./table-samples/TableSamples.vue'))
const route = useRoute()
const router = useRouter()
</script>

<template>
  <div class="sample-tabs">
    <ElTabs class="workspace-tabs" :model-value="route.query.view === 'tables' ? 'tables' : 'print'"
      @tab-change="(view: string | number) => router.replace({ query: view === 'tables' ? { view } : {} })">
      <ElTabPane label="打印单据" name="print" />
      <ElTabPane label="业务表格" name="tables" />
    </ElTabs>
  </div>
  <KeepAlive>
    <TableSamples v-if="route.query.view === 'tables'" class="tables" />
    <PrintSamples v-else />
  </KeepAlive>
</template>

<style scoped>
.sample-tabs, .tables { margin: 0 auto; padding: 0 24px; max-width: 1800px; }
.sample-tabs { padding-top: 12px; }
@media (max-width: 850px) { .sample-tabs, .tables { padding-inline: 14px; } }
@media print { .sample-tabs { display: none; } }
</style>

<style>
.sample-group-title {
  width: fit-content;
  margin: 14px 12px 6px;
  font-size: 18px;
  font-weight: 700;
  color: #065f46;
}
@supports (background-clip: text) {
  .sample-group-title {
    background: linear-gradient(90deg, #064e3b, #00854b);
    background-clip: text;
    color: transparent;
  }
}
</style>
