<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const PrintSamples = defineAsyncComponent(() => import('@/playground/documents/PrintSamplesView.vue'))
const TableSamples = defineAsyncComponent(() => import('./table-samples/TableSamples.vue'))
const ReportSamples = defineAsyncComponent(() => import('./table-samples/ReportSamples.vue'))
const CodeRules = defineAsyncComponent(() => import('./table-samples/CodeRules.vue'))
const FinishingGenerator = defineAsyncComponent(() => import('./table-samples/FinishingGenerator.vue'))
const DatabaseDesign = defineAsyncComponent(() => import('./table-samples/DatabaseDesign.vue'))
const route = useRoute()
const router = useRouter()
const view = computed(() => {
  const value = route.query.view
  return value === 'reports' || value === 'tables' || value === 'codes' || value === 'database' || value === 'finishing' ? value : 'print'
})
</script>

<template>
  <div class="sample-tabs">
    <ElTabs class="workspace-tabs" :model-value="view"
      @tab-change="(tab: string | number) => router.replace({ query: tab === 'print' ? {} : { view: tab } })">
      <ElTabPane label="打印单据" name="print" />
      <ElTabPane label="业务表格" name="tables" />
      <ElTabPane label="部门报表" name="reports" />
      <ElTabPane label="编码规则" name="codes" />
      <ElTabPane label="表面效果编码" name="finishing" />
      <ElTabPane label="数据库表设计" name="database" />
    </ElTabs>
  </div>
  <KeepAlive>
    <DatabaseDesign v-if="view === 'database'" class="tables" />
    <FinishingGenerator v-else-if="view === 'finishing'" class="tables" />
    <CodeRules v-else-if="view === 'codes'" class="tables" />
    <ReportSamples v-else-if="view === 'reports'" class="tables" />
    <TableSamples v-else-if="view === 'tables'" class="tables" />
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
