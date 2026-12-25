<script setup lang="ts">
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { computed, ref, shallowRef } from 'vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { permissions, engineering, catalog } from './catalog'
import { ledger, picking, stocks } from './materials'
import { planning, quality, workshop } from './production'
import { sales } from './sales'
import { reports } from './reports'
import SampleTable from './SampleTable.vue'
import { downloadSample } from '@/playground/documents/sampleWorkbook'
import type { Sample, SampleRow } from './sample'

const machining = '机加部（CNC、NC、钻床）'
const assembly = '组装部（装配、焊接）'
const surface = '表面处理部（打磨、振机）'
const outsource = '委外部（外发）'
const processing = ['冲压部', machining, surface, assembly]
const production = [...processing, outsource]
const qualityDept = '品质部（QC）'

function mainTables(samples: Sample[], scopes: Record<string, string[]>) {
  return samples.flatMap(sample => {
    const owners = scopes[sample.key]
    if (!owners) return []
    const shared = owners.length > 1
    const scope = shared ? owners.map(name => name.split('（')[0]!.replace(/部$/, '')).join('、') : owners[0]!
    return [{ ...sample, scope, shared, departments: owners.join('、') }]
  })
}

const groups = [
  { name: '生产计划', tables: mainTables(planning, {
    'planning.orders': ['PMC'], 生产计划: ['PMC'], 备料计划: ['PMC'], 排产: ['PMC'],
  }) },
  { name: '工序与派工', tables: mainTables(workshop, {
    工序任务: [...production, qualityDept], 冲压任务: ['冲压部'], 派工: processing, 装配派工: [assembly], 委外派工: [outsource],
  }) },
  { name: '领料', tables: mainTables(picking, {
    领料申请: [machining, surface, assembly, outsource], 领料处理: ['仓库部'],
  }) },
  { name: '物料与库存', tables: mainTables(stocks, {
    库存: ['仓库部'], 工序内物料: production, 在单物料: [...production, 'PMC'],
  }) },
  { name: '品质', tables: mainTables(quality, { 送检单: [qualityDept], 品质部物料: [qualityDept] }) },
  { name: '操作流水', tables: mainTables(ledger, {
    操作流水: [...production, qualityDept, '仓库部', 'PMC', '业务部'],
  }) },
  { name: '工人与工艺', tables: mainTables(catalog, {
    工人: [...processing, qualityDept], 加工商: [outsource], 工艺: [...processing, qualityDept], 委外工艺: [outsource], 工艺路线: processing,
  }) },
  { name: '工程产品', tables: mainTables(engineering, { 产品目录: ['工程部'] }) },
  { name: '订单与销售', tables: mainTables(sales, {
    'sales.orders': ['业务部'], 成品库存: ['业务部'], 销售出库: ['业务部'],
  }) },
  { name: '生产报表', tables: mainTables(reports, { 生产进度总表: ['PMC'], 部门生产进度: ['PMC'] }) },
  { name: '账户与权限', tables: mainTables(permissions, { 账户管理: ['系统管理员'], 管理员账户: ['系统管理员'] }) },
]

const count = groups.reduce((sum, group) => sum + group.tables.length, 0)
const selected = shallowRef(groups[0]!.tables[0]!)
const keyword = ref('')
const search = ref('')
const filtered = computed(() => groups.map(group => ({
  ...group, tables: group.tables.filter(sample =>
    [group.name, sample.title, sample.departments, ...sample.columns].some(text => text.toLowerCase().includes(keyword.value.trim().toLowerCase()))),
})).filter(group => group.tables.length))
const rows = computed(() => {
  const term = search.value.trim().toLowerCase()
  if (!term) return selected.value.rows
  return selected.value.rows.filter(row => [row, ...(row.detail?.rows ?? [])].some(item =>
    item.cells.flat().join(' ').toLowerCase().includes(term)))
})

function download() {
  const { title, columns, scope } = selected.value
  const visible = (labels: string[]) => labels.filter(key => key !== '操作')
  const values = (labels: string[], row: SampleRow) => row.cells.flatMap((value, index) =>
    labels[index] === '操作' ? [] : [Array.isArray(value) ? value.join(' · ') : value])
  const footer = rows.value.flatMap(row => {
    if (!row.detail) return []
    const detail = row.detail
    return [[], [detail.title, values(columns, row)[0]!], visible(detail.columns),
      ...detail.rows.map(line => values(detail.columns, line))]
  })
  downloadSample({
    title, filename: scope + '-' + title, columns: visible(columns),
    lines: rows.value.map(row => values(columns, row)), footer,
  })
}

function select(sample: typeof selected.value) {
  selected.value = sample
  search.value = ''
}
</script>

<template>
  <main class="table-lab">
    <aside class="erp-surface">
      <SearchFilters v-model:search="keyword" placeholder="搜索表格、列名、部门或工序" />
      <nav aria-label="表格目录">
        <section v-for="group in filtered" :key="group.name">
          <h2 class="sample-group-title">{{ group.name }}</h2>
          <button v-for="sample in group.tables" :key="sample.key" :aria-current="selected === sample"
            :class="{ shared: sample.shared }" @click="select(sample)">
            <span>{{ sample.title }}</span>
            <small class="erp-muted" :title="sample.departments">{{ sample.scope }}</small>
          </button>
        </section>
        <ElEmpty v-if="!filtered.length" :image-size="56" description="无匹配表格" />
      </nav>
    </aside>
    <ElSelect class="mobile" :model-value="selected" value-key="key" filterable aria-label="选择表格" @change="select">
      <ElOptionGroup v-for="group in groups" :key="group.name" :label="group.name">
        <ElOption v-for="sample in group.tables" :key="sample.key" :value="sample" :label="sample.title + ' · ' + sample.scope" />
      </ElOptionGroup>
    </ElSelect>
    <DataTableCard v-model:search="search" search-placeholder="搜索当前表格">
      <template #title>{{ selected.title }}</template>
      <template #summary><span class="erp-muted">共 {{ count }} 张表 · 只读模拟数据</span></template>
      <template #actions><ElButton type="primary" :disabled="!rows.length" @click="download">导出 Excel</ElButton></template>
      <SampleTable :key="selected.key" :sample="selected" :rows="rows" />
    </DataTableCard>
  </main>
</template>

<style scoped>
.table-lab { display: grid; grid-template-columns: 260px minmax(0, 1fr); gap: 20px; align-items: start; }
aside { display: flex; flex-direction: column; gap: 8px; padding: 12px; max-height: calc(100dvh - 110px); min-height: 240px; }
nav { overflow-y: auto; }
button { display: flex; align-items: center; justify-content: space-between; gap: 6px; text-align: left; border: 0; color: inherit; background: none; padding: 7px 12px; font-size: 15px; width: 100%; cursor: pointer; border-radius: 6px; }
button:hover { background: var(--erp-surface-sunken); }
button.shared { flex-direction: column; align-items: start; gap: 2px; }
button small { line-height: 1.5; font-size: 12px; font-weight: 400; }
button[aria-current="true"] { color: var(--erp-primary); background: var(--erp-primary-soft); font-weight: 600; }
.erp-muted { font-size: 13px; }
.mobile { display: none; }
@media (max-width: 850px) {
  .table-lab { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  aside { display: none; }
  .mobile { display: block; }
}
</style>
