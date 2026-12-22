<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import ProductCell from './ProductCell.vue'
import { DialogSummary, DialogQuantity, DialogSection, ComplexFormDialog } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useCommand } from '@/api/command'
import type { CustomerOrder } from '@/features/customer-orders'
import type { SalesStock } from '../api/salesDispatch'
import type { MaterialResult } from '../api/materials'
import FinishedStocksCard from './FinishedStocksCard.vue'

const props = defineProps<{ order: CustomerOrder }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const openItems = computed(() => props.order.items
  .map((item, index) => ({ ...item, lineNo: index + 1 }))
  .filter(item => item.quantity > item.delivered_quantity))
type OrderItem = (typeof openItems.value)[number]
type Line = { item: OrderItem; stock: SalesStock; quantity: number }
const expanded = ref(openItems.value.slice(0, 1).map(item => item.id))
const lines = ref<Line[]>([])
const allocated = computed(() => {
  const totals = new Map<number, number>()
  for (const { item, quantity } of lines.value) {
    if (Number.isSafeInteger(quantity) && quantity > 0) totals.set(item.id, (totals.get(item.id) ?? 0) + quantity)
  }
  return totals
})
const error = ref('')
const busy = ref(false)

function limit(id: number, stock: SalesStock, editing?: Line) {
  const item = openItems.value.find(row => row.id === id)
  if (!item) return 0
  let remaining = item.quantity - item.delivered_quantity
  let available = stock.available_quantity
  for (const line of lines.value) {
    if (line === editing) continue
    const count = Number.isSafeInteger(line.quantity) && line.quantity > 0 ? line.quantity : 0
    const sameStock = line.stock.stock_in_warehouse_id === stock.stock_in_warehouse_id
    if (sameStock) available -= count
    if (line.item.id !== id) continue
    if (sameStock || line.stock.edition !== stock.edition || line.stock.product_code !== stock.product_code
      || line.stock.version !== stock.version) return 0
    remaining -= count
  }
  return Math.max(0, Math.min(remaining, available))
}

function add(item: OrderItem, stock: SalesStock) {
  if (busy.value || lines.value.length >= 200) return
  const quantity = limit(item.id, stock)
  if (quantity) lines.value.push({ item, stock, quantity })
}

const edited = ref<Line>()
const quantityError = computed(() => {
  // 多行共用库存时，优先指出刚修改的行。
  const current = edited.value
  const ordered = current && lines.value.includes(current)
    ? [current, ...lines.value.filter(line => line !== current)] : lines.value
  for (const line of ordered) {
    const max = limit(line.item.id, line.stock, line)
    const issue = quantityIssue('出库数', line.quantity)
      || (line.quantity > max ? `本次最多可出库 ${max} 件，请核对未交数和库存` : '')
    if (issue) return `订单第 ${line.item.lineNo} 行（${line.stock.warehouse_name}），${issue}`
  }
  return ''
})
watch(lines, () => { error.value = '' }, { deep: true })

async function save() {
  if (busy.value || quantityError.value) return
  if (!lines.value.length) {
    error.value = warnInput('请选择出库库存')
    return
  }
  busy.value = true
  error.value = ''
  try {
    const result = await submit<MaterialResult>('post', '/sales-shipments', {
      order_no: props.order.no,
      lines: lines.value.map(line => ({
        order_item_id: line.item.id, stock_in_warehouse_id: line.stock.stock_in_warehouse_id, quantity: line.quantity,
      })),
    })
    ElMessage.success(`出库单 ${result.data.record_no} 已创建，待仓库确认`)
    emit('saved')
  } catch (cause) {
    error.value = showActionError(cause, '销售开单失败')
  } finally { busy.value = false }
}
</script>

<template>
  <ComplexFormDialog :model-value="true" title="销售出库" @closed="emit('close')" size="lg" :busy="busy">
    <DialogSummary :items="{ 客户: order.customer_name, 客户单号: order.no }" />
    <DialogSection title="订单明细">
      <ElTable :data="openItems" row-key="id" :expand-row-keys="expanded"
        empty-text="暂无未交明细">
        <ElTableColumn type="expand">
          <template #default="{ row: item }">
            <FinishedStocksCard :key="item.id" :order-no="order.no" :order-item-id="item.id">
              <template #available="{ stock }">{{ limit(item.id, stock) }}</template>
              <template #actions="{ stock }">
                <ElButton link type="primary" :disabled="busy || !limit(item.id, stock) || lines.length >= 200"
                  @click="add(item, stock)">划拨</ElButton>
              </template>
            </FinishedStocksCard>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="lineNo" label="订单行" width="82" />
        <ElTableColumn prop="customer_product_code" label="客编" min-width="140" />
        <ElTableColumn prop="note" label="备注" show-overflow-tooltip />
        <ElTableColumn label="未交" width="100">
          <template #default="{ row }">{{ row.quantity - row.delivered_quantity }}</template>
        </ElTableColumn>
        <ElTableColumn label="本次划拨" width="110">
          <template #default="{ row }">{{ allocated.get(row.id) ?? 0 }}</template>
        </ElTableColumn>
      </ElTable>
    </DialogSection>
    <DialogSection v-if="lines.length" title="出库明细">
      <ElTable :data="lines">
        <ElTableColumn prop="item.lineNo" label="订单行" width="82" />
        <ElTableColumn prop="item.customer_product_code" label="客编" min-width="130" />
        <ElTableColumn prop="stock.warehouse_name" label="仓位" />
        <ElTableColumn label="厂编" min-width="165">
          <template #default="{ row }"><ProductCell :product="row.stock" /></template>
        </ElTableColumn>
        <ElTableColumn label="出库数" width="180">
          <template #default="{ row }"><DialogQuantity label="出库数" v-model="row.quantity" @update:model-value="edited = row" :min="1" :max="limit(row.item.id, row.stock, row)" :disabled="busy" /></template>
        </ElTableColumn>
        <ElTableColumn width="76"><template #default="{ $index }"><ElButton link type="danger" :disabled="busy" @click="lines.splice($index, 1)">移除</ElButton></template></ElTableColumn>
      </ElTable>
    </DialogSection>
    <ElAlert v-if="quantityError || error" :title="quantityError || error" type="error" :closable="false" />
    <template v-if="lines.length" #leading>已划拨 {{ allocated.size }} 条订单明细</template>
    <template #footer>
      <ElButton :loading="busy" :disabled="!lines.length || !!quantityError" type="primary" @click="save">确认开单</ElButton>
    </template>
  </ComplexFormDialog>
</template>
