<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { invalidateQueries } from '@/shared/api/queryReuse'
import { useTabRefresh } from '@/features/production-ui'
import { showActionError } from '@/shared/feedback/actionMessage'
import { ElMessage } from 'element-plus'
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { getApiErrorDetail } from '@/shared/api/request'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { exportReport, queryReport, type ReportPage, type ReportRequest } from './reports'

const props = defineProps<{ request: ReportRequest; title: string; canPreview: boolean; canExport: boolean; inDialog?: boolean; pending?: boolean }>()
const result = shallowRef<ReportPage>()
const direction = ref<'ascending' | 'descending'>('descending')
const request = computed<ReportRequest>(() => ({
  department: props.request.department,
  filters: { ...props.request.filters, descending: direction.value === 'descending' },
}))
const tableKey = computed(() => props.request.department + '.' + props.request.filters.report_type)
function format(value: unknown, label: string) {
  if (value == null || value === '') return '-'
  if (['金额', '时薪', '单价'].includes(label)) return Number(value).toFixed(2)
  if (label.endsWith('时间')) return formatBusinessDateTime(String(value))
  return typeof value === 'number' ? value.toLocaleString('zh-CN') : String(value)
}
function summary() {
  if (!result.value) return []
  const { columns, sums } = result.value
  return columns.map(({ key, label }, index) => !index ? '合计' : key in sums ? format(sums[key], label) : '')
}
const loading = ref(false)
const exporting = ref(false)
const error = ref('')
const current = ref(1)
const cursors: (string | null)[] = [null]
let preview: AbortController | undefined
let download: AbortController | undefined

useTabRefresh('reports', () => load())
function reset() {
  preview?.abort()
  download?.abort()
  current.value = 1
  cursors.length = 1
  loading.value = false
  exporting.value = false
  error.value = ''
}
watch(tableKey, () => { direction.value = 'descending' })
watch([request, () => props.canPreview, () => props.canExport], () => {
  reset()
  result.value = undefined
  void load(1)
}, { immediate: true })
onBeforeUnmount(reset)

async function load(page = current.value): Promise<void> {
  if (!props.canPreview || loading.value) return
  const cursor = cursors[page - 1]
  if (cursor === undefined) return
  const controller = new AbortController()
  preview = controller
  loading.value = true
  error.value = ''
  try {
    const response = await queryReport(request.value, cursor, controller.signal, true)
    if (controller.signal.aborted) return
    cursors.length = page
    if (response.next_cursor) cursors.push(response.next_cursor)
    result.value = response
    current.value = page
  } catch (cause) {
    if (!controller.signal.aborted) error.value = getApiErrorDetail(cause)?.message || '报表预览失败'
  } finally {
    if (preview === controller) loading.value = false
  }
}

async function save() {
  if (!props.canExport || exporting.value) return
  const controller = new AbortController()
  download = controller
  exporting.value = true
  error.value = ''
  try {
    const blob = await exportReport(request.value, controller.signal)
    if (controller.signal.aborted) return
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = (result.value?.title || props.title) + '.xlsx'
    document.body.append(link)
    try {
      link.click()
      ElMessage.success('报表下载已开始')
    } finally {
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    }
  } catch (cause) {
    if (!controller.signal.aborted) error.value = showActionError(cause, '报表导出失败')
  } finally {
    if (download === controller) exporting.value = false
  }
}
</script>
<template>
  <DataTableCard>
    <template #title>{{ result?.title || title }}</template>
    <template v-if="result?.total != null" #summary><span class="erp-muted">{{ result.total }} 条</span></template>
    <template #actions>
      <RefreshButton v-if="canPreview" :loading="loading" :disabled="exporting" @refresh="invalidateQueries(); load(1)" />
      <ElButton v-if="canExport" :loading="exporting" :disabled="loading || pending || result?.total === 0" type="primary" @click="save">导出 Excel</ElButton>
    </template>
    <slot />
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="result && canPreview">
      <ResizableTable :key="tableKey" :width-key="'reports.' + tableKey" :data="result.data" v-loading="loading"
        :show-summary="!!result.data.length" :summary-method="summary" empty-text="无匹配记录" max-height="560"
        :default-sort="{ prop: result.columns[0]?.key, order: direction }"
        @sort-change="({ order }: { order: 'ascending' | 'descending' }) => direction = order">
        <ElTableColumn v-for="(column, i) in result.columns" :key="column.key" :prop="column.key" :label="column.label"
          :sortable="i === 0 ? 'custom' : false" :sort-orders="['descending', 'ascending']"
          :align="column.numeric ? 'right' : 'center'"
          :min-width="column.numeric ? Math.max(80, column.label.length * 16 + 36) : column.label.endsWith('时间') ? 178 : ['厂编', '物料'].includes(column.label) ? 158 : 128">
          <template #default="{ row }">
            <TableIdentity v-if="column.label === '厂编' && row[column.key]?.split('\\n').length === 2"
              :primary="row[column.key].split('\\n')[0]" :secondary="row[column.key].split('\\n')[1]" />
            <span v-else class="report-value">{{ format(row[column.key], column.label) }}</span>
          </template>
        </ElTableColumn>
      </ResizableTable>
      <ElPagination :current-page="current" :page-count="cursors.length" layout="prev, next"
        :disabled="loading || exporting" @update:current-page="load" />
    </template>
  </DataTableCard>
</template>
<style scoped>
.report-value { white-space: pre-line; }
.erp-muted { font-size: 13px; }
.el-pagination { margin-top: 20px; max-width: 100%; overflow-x: auto; }
</style>
