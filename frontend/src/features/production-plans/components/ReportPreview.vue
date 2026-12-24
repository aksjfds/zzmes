<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { invalidateQueries } from '@/api/queryReuse'
import { useTabRefresh } from '../api/tabQueries'
import { showActionError } from '@/shared/feedback/actionMessage'
import { ElMessage } from 'element-plus'
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { getApiErrorDetail } from '@/api/request'
import { factoryCodeFields, hasProductEdition } from '@/shared/format/factoryCode'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import ProductionProgressTable from './ProductionProgressTable.vue'
import { exportReport, queryReport, type ReportPage, type ReportRequest } from '../api/reports'

const props = defineProps<{ request: ReportRequest; title: string; canPreview: boolean; canExport: boolean; inDialog?: boolean }>()
const result = shallowRef<ReportPage>()
const previewTable = computed(() => {
  const { columns = [], data = [] } = result.value ?? {}
  const keys = new Set(columns.map(column => column.key))
  const combined = ['product_code', 'version', 'edition'].every(key => keys.has(key))
    && data.every(hasProductEdition)
  return {
    columns: columns.filter(({ key }) => !key.endsWith('_id') && !key.endsWith('node_code')
      && !(combined && (key === 'version' || key === 'edition'))),
    rows: combined ? data.map(factoryCodeFields) : data,
  }
})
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
  result.value = undefined
  current.value = 1
  cursors.length = 1
  loading.value = false
  exporting.value = false
  error.value = ''
}
watch([() => props.request, () => props.canPreview, () => props.canExport], reset)
watch([() => props.request.filters.report_type, () => props.request.department, () => props.canPreview],
  () => { void load(1) }, { immediate: true })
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
    const response = await queryReport(props.request, cursor, controller.signal, props.inDialog)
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
    const blob = await exportReport(props.request, controller.signal)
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
    <template #actions>
      <RefreshButton v-if="canPreview" :loading="loading" :disabled="exporting" @refresh="invalidateQueries(); load(1)" />
      <ElButton v-if="canExport" :loading="exporting" :disabled="loading" @click="save">导出XLSX</ElButton>
    </template>
    <slot />
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template v-if="result && canPreview">
      <ProductionProgressTable v-if="request.department === undefined"
        :key="request.filters.report_type" :type="request.filters.report_type" :data="result.data" v-loading="loading" />
      <ResizableTable v-else :key="request.filters.report_type" :width-key="'reports.' + request.filters.report_type"
        :data="previewTable.rows" v-loading="loading" empty-text="无匹配记录" max-height="560">
        <ElTableColumn v-for="column in previewTable.columns" :key="column.key" :prop="column.key" :label="column.label"
          :class-name="column.numeric ? 'data-metric' : ['plan_no', 'product_code', 'item_code'].includes(column.key) ? 'data-reference' : ''"
          :align="column.numeric ? 'right' : 'left'" :min-width="column.numeric ? 126 : 160" />
      </ResizableTable>
      <ElPagination :current-page="current" :page-count="cursors.length" layout="prev, next"
        :disabled="loading || exporting" @update:current-page="load" />
    </template>
  </DataTableCard>
</template>
<style scoped>
.el-pagination { margin-top: 20px; max-width: 100%; overflow-x: auto; }
</style>
