<script setup lang="ts">
import TableIdentity from '@/shared/table/TableIdentity.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { computed, ref, watch } from 'vue'
import { formatTimeCell } from '@/shared/format/dateTime'
import {
  actionLabel, ledgerActionOptions, ledgerDocumentLabel, type DocumentKind, type LedgerRow,
} from '../api/operations'
import { readRows } from '../api/materials'
import { usePage } from '../api/usePage'
import PagedTableCard from './PagedTableCard.vue'
import LedgerDetailDialog from './LedgerDetailDialog.vue'
import ProductCell from './ProductCell.vue'
import ProductionDocumentPrintDialog from './ProductionDocumentPrintDialog.vue'
import { useAuthStore } from '@/stores/auth'
import ReversalButton from './ReversalButton.vue'

const props = defineProps<{ refreshVersion?: number }>()
const emit = defineEmits<{ reversed: [] }>()
const auth = useAuthStore()
const actionOptions = computed(() => ledgerActionOptions(auth.user?.department_code ?? null, auth.user?.role))
const keyword = ref('')
const operator = ref('')
const action = ref('')
const dates = ref<[string, string] | null>(null)
const query = ref({})
watch([keyword, operator, action, dates], (_, __, cleanup) => {
  const timer = window.setTimeout(() => {
    query.value = {
      keyword: keyword.value.trim() || undefined, actor_name: operator.value.trim() || undefined,
      ...actionOptions.value.get(action.value)?.filters, date_from: dates.value?.[0], date_to: dates.value?.[1],
    }
  }, 300)
  cleanup(() => window.clearTimeout(timer))
})
const page = usePage((cursor, page_number) => readRows<LedgerRow>('/operations', { ...query.value, cursor, page_number }), [query, () => props.refreshVersion], 50, 'ledger')
const { rows, loading } = page
const selected = ref<LedgerRow>()
const detailVersion = ref(0)
function clearDetails() {
  selected.value = undefined
  detailVersion.value++
}
watch(loading, pending => { if (pending) clearDetails() })
watch(() => auth.user, clearDetails, { deep: true })

const printableKinds: readonly DocumentKind[] = [
  'assignment', 'repair', 'processing_record', 'material_request', 'quality_assignment', 'inspection_result',
]
function printableKind(recordKind: string) {
  if (!auth.hasPermission('document:print')) return
  if (recordKind === 'material_request' && auth.user?.role === 'production' && !auth.hasPermission('material-request:view')) return
  if (['inspection_result', 'quality_assignment'].includes(recordKind)
    && (auth.user?.department_code === 'qc' || auth.user?.role === 'planner') && !auth.hasPermission('qc:history')) return
  return printableKinds.find(kind => kind === recordKind)
}

const printRecord = ref<{ kind: DocumentKind; no: string; title: string }>()
const ledgerRows = computed(() => rows.value.map(row => {
  const plans = new Set(row.materials.map(item => item.plan_no).filter(Boolean))
  if (row.record_kind === 'production_plan' || row.record_kind === 'stocking_plan') plans.add(row.record_no)
  const products = new Map<string, LedgerRow['materials'][number]>()
  const materials = new Map<string, LedgerRow['materials'][number]>()
  for (const item of row.materials) {
    products.set(JSON.stringify([item.product_code, item.version, item.edition]), item)
    materials.set(JSON.stringify([item.product_code, item.item_code]), item)
  }
  return {
    ...row,
    plan: [...plans].join('、'),
    products,
    record: row.record_no !== row.no && !plans.has(row.record_no) ? row.record_no : '',
    printable: printableKind(row.record_kind),
    items: [...materials.values()],
  }
}))

</script>
<template>
  <PagedTableCard :page="page" title="操作流水" v-model:search="keyword" search-placeholder="计划号 / 厂编 / 物料编码 / 单号">
    <template #filters>
      <ElSelect v-model="action" clearable filterable placeholder="操作类型">
        <ElOption v-for="[key, option] in actionOptions" :key="key" :value="key" :label="option.label" />
      </ElSelect>
      <ElInput v-model="operator" placeholder="操作人" clearable maxlength="200" />
      <ElDatePicker v-model="dates" type="daterange" range-separator="至" value-format="YYYY-MM-DD" start-placeholder="开始日期" end-placeholder="结束日期" />
    </template>
    <ResizableTable width-key="operations.ledger" :data="ledgerRows" v-loading="loading" row-key="no" empty-text="暂无操作流水">
      <ElTableColumn label="操作内容" min-width="175">
        <template #default="{ row }">
          <ElSpace :size="4">
            <ElTag size="small" :type="row.reversal_ledger_no ? 'info' : 'primary'">{{ actionLabel(row) }}</ElTag>
            <ElTag v-if="row.original_ledger_no === row.no" size="small" type="info">已撤回</ElTag>
          </ElSpace>
          <div v-if="row.record" class="erp-muted">
            <ElButton v-if="row.printable" link type="primary"
              @click="printRecord = { kind: row.printable, no: row.record, title: ledgerDocumentLabel(row) }">{{ row.record }}</ElButton>
            <template v-else>{{ row.record }}</template>
          </div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="去向" min-width="170">
        <template #default="{ row }">
          <span v-if="!row.routes.length">—</span>
          <div v-for="route in row.routes" :key="route">{{ route }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="plan" label="计划号" class-name="data-reference" min-width="145">
        <template #default="{ row }">{{ row.plan || '—' }}</template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="165">
        <template #default="{ row }">
          <span v-if="!row.products.size">—</span>
          <ProductCell v-for="[key, product] in row.products" :key="key" :product="product" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155">
        <template #default="{ row }">
          <span v-if="!row.items.length">—</span>
          <TableIdentity v-for="(item, index) in row.items" :key="index"
            :primary="item.item_name || item.item_code" :secondary="item.item_code" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="数量" class-name="data-metric" align="right" min-width="85">
        <template #default="{ row }">{{ row.quantity ?? '—' }}</template>
      </ElTableColumn>
      <ElTableColumn prop="actor_name" label="操作人" min-width="100">
        <template #default="{ row }">{{ row.actor_name || '—' }}</template>
      </ElTableColumn>
      <ElTableColumn prop="operated_at" label="操作时间" :formatter="formatTimeCell" min-width="165" />
      <ElTableColumn label="操作" width="126" fixed="right" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <ElButton link type="primary" @click="selected = row">详情</ElButton>
          <ReversalButton v-if="row.can_reverse && auth.hasPermission(['ledger:reverse', 'ledger:reverse-others'])"
            :operation="row" @reversed="page.refresh(); emit('reversed')" />
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <ProductionDocumentPrintDialog v-if="printRecord" :title="printRecord.title" :kind="printRecord.kind"
    :number="printRecord.no" @closed="printRecord = undefined" />
  <KeepAlive :key="detailVersion" :max="page.pageSize">
    <LedgerDetailDialog v-if="selected" :key="selected.no" :selected="selected" @closed="selected = undefined" />
  </KeepAlive>
</template>
