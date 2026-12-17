<script setup lang="ts">
import { FormDialog } from '@/shared/dialog'
import { showActionError } from '@/shared/feedback/actionMessage'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useCommand } from '@/api/command'
import { getApiErrorDetail } from '@/api/request'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { warehouseSources, type Source } from '../api/materials'
import type { Shipment, ShipmentLine } from '../api/salesDispatch'

const props = defineProps<{ shipment: Shipment }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
type Choice = Source & { take: number | undefined }
type Allocation = { line: ShipmentLine; choices: Choice[] }
const lines = ref<Allocation[]>([])
const shortage = ref(false)
const total = computed(() => props.shipment.lines.reduce((sum, line) => sum + line.quantity, 0))
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const readError = ref('')
let active = true

async function load() {
  if (loading.value || saving.value) return
  loading.value = true
  shortage.value = false
  readError.value = ''
  error.value = ''
  lines.value = []
  try {
    const sources = new Map<number, Source[]>()
    const allocated = new Map<number, number>()
    const prepared: typeof lines.value = []
    for (const line of props.shipment.lines) {
      if (!active) return
      const stockId = line.stock_in_warehouse_id
      const available = sources.get(stockId) ?? await warehouseSources(stockId, '/sales-shipments/sources')
      if (!sources.has(stockId)) {
        available.sort((a, b) => Date.parse(a.received_at) - Date.parse(b.received_at)
          || a.source_ledger_line_id - b.source_ledger_line_id)
        sources.set(stockId, available)
      }
      let remaining = line.quantity
      const choices = available.map(source => {
        const id = source.source_ledger_line_id
        const used = allocated.get(id) ?? 0
        const take = Math.min(remaining, source.available_quantity - used)
        allocated.set(id, used + take)
        remaining -= take
        return { ...source, take }
      })
      if (remaining > 0) shortage.value = true
      prepared.push({ line, choices })
    }
    if (active) lines.value = prepared
  } catch (cause) {
    readError.value = getApiErrorDetail(cause)?.message || '出库来源读取失败'
  } finally { loading.value = false }
}

const sourceTotals = computed(() => {
  const totals = new Map<number, number>()
  for (const { choices } of lines.value) {
    for (const source of choices) {
      const id = source.source_ledger_line_id
      totals.set(id, (totals.get(id) ?? 0) + (source.take ?? 0))
    }
  }
  return totals
})

function available(source: Choice) {
  const used = sourceTotals.value.get(source.source_ledger_line_id) ?? 0
  return source.available_quantity - used + (source.take ?? 0)
}

const rows = computed(() => lines.value.map(({ line, choices }) => {
  const assigned = choices.reduce((sum, source) => sum + (source.take ?? 0), 0)
  return { line, choices, assigned, difference: line.quantity - assigned }
}))

const ready = computed(() => !loading.value && !readError.value && lines.value.length > 0
  && lines.value.length === props.shipment.lines.length
  && rows.value.every(row => row.difference === 0 && row.choices.every(source => {
    const take = source.take ?? 0
    return Number.isSafeInteger(take) && take >= 0 && take <= available(source)
  })))

async function confirm() {
  if (saving.value || !ready.value) return
  saving.value = true
  error.value = ''
  try {
    await submit('post', '/sales-shipments/actions', { action: 'confirm',
      lines: lines.value.map(({ line, choices }) => ({
        shipment_line_id: line.id,
        sources: choices.filter(source => (source.take ?? 0) > 0).map(source => ({
          source_ledger_line_id: source.source_ledger_line_id, quantity: source.take,
        })),
      })),
    }, { shipment_no: props.shipment.no })
    ElMessage.success('已确认出库')
    emit('saved')
  } catch (cause) {
    error.value = showActionError(cause, '确认出库失败')
  } finally { saving.value = false }
}

onMounted(load)
onBeforeUnmount(() => { active = false })
</script>

<template>
  <FormDialog :model-value="true" :title="'确认出库 · ' + shipment.no" @closed="emit('close')" size="lg" :busy="saving">
    <ElDescriptions :column="2">
      <ElDescriptionsItem label="客户">{{ shipment.customer_name }}</ElDescriptionsItem>
      <ElDescriptionsItem label="客户单号">{{ shipment.order_no }}</ElDescriptionsItem>
    </ElDescriptions>
    <LoadErrorAlert :message="readError" :loading="loading" @retry="load" />
    <ElTable v-if="!readError" v-loading="loading" :data="rows" row-key="line.id" max-height="52vh">
      <ElTableColumn type="expand">
        <template #default="{ row }">
          <ElTable :data="row.choices" max-height="30vh" row-key="source_ledger_line_id" empty-text="暂无可用库存">
            <ElTableColumn v-if="row.choices.some((choice: Choice) => choice.inbound_no)" label="入库单号" min-width="150">
              <template #default="{ row: source }">{{ source.inbound_no || '—' }}</template>
            </ElTableColumn>
            <ElTableColumn label="入库时间" width="165">
              <template #default="{ row: source }">{{ formatBusinessDateTime(source.received_at) }}</template>
            </ElTableColumn>
            <ElTableColumn label="可用" align="right" width="100">
              <template #default="{ row: source }">{{ available(source) }}</template>
            </ElTableColumn>
            <ElTableColumn label="本次出库" align="center" width="190">
              <template #default="{ row: source }">
                <ElInputNumber v-model="source.take" :min="0" :max="Math.min(row.line.quantity, available(source))"
                  :precision="0" :disabled="saving || !available(source)" aria-label="本次出库数量" />
              </template>
            </ElTableColumn>
          </ElTable>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="line.order_line_no" label="订单行" width="82" />
      <ElTableColumn prop="line.customer_product_code" label="客编" min-width="135" />
      <ElTableColumn label="厂编 / 版本 / 版号" min-width="185">
        <template #default="{ row }">{{ row.line.product_code }} · {{ row.line.version }} / {{ row.line.edition }}</template>
      </ElTableColumn>
      <ElTableColumn prop="line.warehouse_name" label="仓位" min-width="115" />
      <ElTableColumn prop="line.quantity" label="应出库" width="95" align="right" />
      <ElTableColumn label="已分配" width="145" align="right">
        <template #default="{ row }">
          {{ row.assigned }}
          <ElTag v-if="row.difference" size="small" type="danger">
            {{ row.difference > 0 ? '缺' : '多' }} {{ Math.abs(row.difference) }}
          </ElTag>
        </template>
      </ElTableColumn>
    </ElTable>
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template #leading>
      <strong>合计 {{ total }} 件</strong>
      <ElButton v-if="!loading && !readError && (shortage || error)" link type="primary" :disabled="saving" @click="load">
        刷新库存
      </ElButton>
    </template>
    <template #footer>
      <ElButton :loading="saving" :disabled="!ready" type="primary" @click="confirm">确认出库</ElButton>
    </template>
  </FormDialog>
</template>
