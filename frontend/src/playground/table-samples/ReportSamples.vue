<script setup lang="ts">
import { computed, reactive, shallowRef } from 'vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import { departments, type PreviewReport, type ReportRow } from './departmentReports'
import { downloadSample } from '@/playground/documents/sampleWorkbook'

const reports = departments.flatMap(group => group.reports)
const selected = shallowRef(reports[0]!)
const filters = reactive(reports.map(() => ({
  search: '', dates: null as string[] | null, operation: '', department: '', order: 'descending' as string | null,
})))
const current = computed(() => filters[reports.indexOf(selected.value)]!)
const choices = (rows: ReportRow[], field: string) => [...new Set(rows.map(r => String(r[field])))]
const owners = computed(() => selected.value.columns.includes('部门') ? choices(selected.value.rows, '部门') : [])
const scoped = computed(() => selected.value.rows.filter(r => !current.value.department || r.部门 === current.value.department))
const operations = computed(() => choices(scoped.value, '工序'))
const rows = computed(() => {
  const { search, dates, operation, order } = current.value
  const { columns, date } = selected.value
  const term = search.trim().toLowerCase()
  const data = scoped.value.filter(row => {
    const day = String(row[date]).slice(0, 10)
    return (!operation || row.工序 === operation) && (!dates || (day >= dates[0]! && day <= dates[1]!))
      && (!term || columns.some(key => String(row[key]).toLowerCase().includes(term)))
  })
  return order ? data.sort((a, b) => String(a[date]).localeCompare(String(b[date])) * (order === 'ascending' ? 1 : -1)) : data
})
function numeric(key: string) { return typeof selected.value.rows[0]?.[key] === 'number' }
function display(key: string, value: string | number) {
  if (typeof value !== 'number') return value
  return ['金额', '单价', '时薪'].includes(key) ? value.toFixed(2) : value.toLocaleString('zh-CN')
}
const sums = computed(() => selected.value.columns.map((key, i) => {
  if (!i) return '合计'
  if (!numeric(key) || ['单价', '时薪', '单件用量', '装配数', '期初', '期末'].includes(key)) return ''
  return Number(rows.value.reduce((total, row) => total + Number(row[key]), 0).toFixed(2))
}))
function summary() {
  return sums.value.map((value, index) => display(selected.value.columns[index]!, value))
}
function width(key: string) {
  if (key === '出库时间') return 168
  if (key === '物料') return 150
  if (['厂编', '计划号', '来源计划', '客户单号', '加工商', '日期', '单据'].includes(key) || key.endsWith('日期')) return 128
  return Math.max(76, key.length * 16 + 36)
}
function download() {
  const { title, department, columns } = selected.value
  const lines = rows.value.map(row => columns.map(key => row[key]!))
  const widths = columns.map(key => key === '厂编' ? 30 : Math.ceil(width(key) / 7))
  downloadSample({ title, filename: department + '-' + title, columns, lines: [...lines, sums.value], widths, total: true })
}
function select(item: PreviewReport) { selected.value = item }
</script>

<template>
  <main class="report-lab">
    <aside class="erp-surface">
      <nav aria-label="部门报表">
        <section v-for="group in departments" :key="group.name">
          <h2 class="sample-group-title">{{ group.name }}</h2>
          <button v-for="item in group.reports" :key="item.title" :aria-current="selected === item"
            @click="select(item)">{{ item.title }}</button>
        </section>
      </nav>
    </aside>
    <ElSelect class="mobile" :model-value="reports.indexOf(selected)" aria-label="选择部门报表" filterable
      @change="(index: number) => select(reports[index]!)">
      <ElOption v-for="(item, index) in reports" :key="index" :value="index" :label="item.department + ' · ' + item.title" />
    </ElSelect>
    <DataTableCard v-model:search="current.search" search-placeholder="搜索当前报表">
      <template #title>{{ selected.department }} · {{ selected.title }}</template>
      <template #summary><span class="erp-muted">模拟数据 · {{ rows.length }} 条</span></template>
      <template #actions><ElButton type="primary" :disabled="!rows.length" @click="download">导出 Excel</ElButton></template>
      <template #filters>
        <ElSelect v-if="owners.length" v-model="current.department" clearable placeholder="全部部门" aria-label="部门"
          @change="current.operation = ''">
          <ElOption v-for="name in owners" :key="name" :value="name" />
        </ElSelect>
        <ElSelect v-if="selected.columns.includes('工序') && operations.length > 1" v-model="current.operation"
          clearable placeholder="全部工序" aria-label="工序">
          <ElOption v-for="name in operations" :key="name" :value="name" />
        </ElSelect>
        <ElDatePicker v-model="current.dates" type="daterange" value-format="YYYY-MM-DD" range-separator="至"
          start-placeholder="开始日期" end-placeholder="结束日期" :default-value="new Date(2026, 11, 1)" />
      </template>
      <ResizableTable :key="reports.indexOf(selected)" :width-key="'samples.' + selected.department + selected.title"
        :data="rows" max-height="calc(100dvh - 275px)" :show-summary="!!rows.length" :summary-method="summary"
        :default-sort="{ prop: selected.date, order: current.order }" empty-text="无匹配记录"
        @sort-change="({ order }: { order: string | null }) => current.order = order">
        <ElTableColumn v-for="key in selected.columns" :key="key" :prop="key" :label="key" :min-width="width(key)"
          :sortable="key === selected.date ? 'custom' : false" :align="numeric(key) ? 'right' : 'center'">
          <template #default="{ row }">
            <TableIdentity v-if="key === '厂编'" :primary="row.厂编.split('\n')[0]" :secondary="row.厂编.split('\n')[1]" />
            <span v-else>{{ display(key, row[key]) }}</span>
          </template>
        </ElTableColumn>
      </ResizableTable>
    </DataTableCard>
  </main>
</template>

<style scoped>
.report-lab { display: grid; grid-template-columns: 218px minmax(0, 1fr); gap: 20px; align-items: start; }
aside { padding: 0 12px 12px; max-height: calc(100dvh - 110px); overflow-y: auto; }
button { text-align: left; border: 0; color: inherit; background: none; padding: 7px 12px; font-size: 15px; width: 100%; cursor: pointer; border-radius: 6px; }
button:hover { background: var(--erp-surface-sunken); }
button[aria-current="true"] { color: var(--erp-primary); background: var(--erp-primary-soft); font-weight: 600; }
.erp-muted { font-size: 13px; }
.mobile { display: none; }
@media (max-width: 850px) {
  .report-lab { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  aside { display: none; }
  .mobile { display: block; }
}
</style>
