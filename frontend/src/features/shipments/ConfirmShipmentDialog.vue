<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { useRefreshCooldown } from '@/shared/layout/useRefreshCooldown'
import { ProductCell } from '@/features/production-ui'
import { DialogSection, DialogSummary, ComplexFormDialog } from '@/shared/dialog'
import { showActionError } from '@/shared/feedback/actionMessage'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/app/stores/auth'
import { useCommand } from '@/shared/api/command'
import { getApiErrorDetail } from '@/shared/api/request'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { shipmentAvailability, type Shipment, type ShipmentLine } from '@/features/inventory'

const props = defineProps<{ shipment: Shipment }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const canViewStock = useAuthStore().hasPermission('stock:view')
type Allocation = { line: ShipmentLine; assigned?: number; difference?: number }
const rows = ref<Allocation[]>([])
const shortage = ref(false)
const total = computed(() => props.shipment.lines.reduce((sum, line) => sum + line.quantity, 0))
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const readError = ref('')
let active = true

async function load() {
  if (loading.value || saving.value) return
  if (!canViewStock) {
    rows.value = props.shipment.lines.map(line => ({ line }))
    return
  }
  loading.value = true
  shortage.value = false
  readError.value = ''
  error.value = ''
  rows.value = []
  try {
    const balances = new Map<number, number>()
    const prepared: Allocation[] = []
    for (const line of props.shipment.lines) {
      if (!active) return
      const id = line.stock_in_warehouse_id
      if (!balances.has(id)) {
        balances.set(id, await shipmentAvailability(id))
      }
      const available = balances.get(id) ?? 0
      const assigned = Math.min(line.quantity, available)
      balances.set(id, available - assigned)
      prepared.push({ line, assigned, difference: line.quantity - assigned })
    }
    if (active) {
      rows.value = prepared
      shortage.value = prepared.some(row => (row.difference ?? 0) > 0)
    }
  } catch (cause) {
    readError.value = getApiErrorDetail(cause)?.message || '库存读取失败'
  } finally { loading.value = false }
}

const ready = computed(() => !loading.value && !readError.value && !shortage.value
  && rows.value.length > 0 && rows.value.length === props.shipment.lines.length)

async function confirm() {
  if (saving.value || !ready.value) return
  saving.value = true
  error.value = ''
  try {
    await submit('post', '/sales-shipments/actions', { action: 'confirm' }, { shipment_no: props.shipment.no })
    ElMessage.success('已确认出库')
    emit('saved')
  } catch (cause) {
    error.value = showActionError(cause, '确认出库失败')
  } finally { saving.value = false }
}

onMounted(load)
onBeforeUnmount(() => { active = false })

const refreshCooldown = useRefreshCooldown()
</script>

<template>
  <ComplexFormDialog :model-value="true" :title="'确认出库 · ' + shipment.no" @closed="emit('close')" size="lg" :busy="saving">
    <DialogSummary :items="{ 客户: shipment.customer_name, 客户单号: shipment.order_no }" />
    <LoadErrorAlert :message="readError" :loading="loading" @retry="load" />
    <DialogSection v-if="!readError" title="出库明细">
      <ElTable v-loading="loading" :data="rows" row-key="line.id" max-height="52vh">
        <ElTableColumn prop="line.order_line_no" label="订单行" width="82" />
        <ElTableColumn prop="line.customer_product_code" label="客编" min-width="135" />
        <ElTableColumn label="厂编" min-width="185">
          <template #default="{ row }"><ProductCell :product="row.line" /></template>
        </ElTableColumn>
        <ElTableColumn prop="line.warehouse_name" label="仓位" min-width="115" />
        <ElTableColumn prop="line.quantity" label="应出库" width="95" align="right" />
        <ElTableColumn v-if="canViewStock" label="可出库" width="145" align="right">
          <template #default="{ row }">
            {{ row.assigned }}
            <ElTag v-if="row.difference" size="small" type="danger">
              缺 {{ row.difference }} 件
            </ElTag>
          </template>
        </ElTableColumn>
      </ElTable>
    </DialogSection>
    <ElAlert v-if="shortage" title="库存不足，请补足后点击「刷新库存」" type="warning" :closable="false" />
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template #leading>
      <strong>合计 {{ total }} 件</strong>
      <RefreshButton v-if="canViewStock && !loading && !readError && (shortage || error)" link type="primary" :disabled="saving" :cooldown="refreshCooldown" @refresh="load">刷新库存</RefreshButton>
    </template>
    <template #footer>
      <slot name="document" :saving="saving" />
      <ElButton :loading="saving" :disabled="!ready" type="primary" @click="confirm">确认出库</ElButton>
    </template>
  </ComplexFormDialog>
</template>
