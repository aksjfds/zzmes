<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import ProductCell from './ProductCell.vue'
import { DialogSummary, DialogQuantity, DialogSection, ComplexFormDialog, BaseDialog } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useCommand } from '@/api/command'
import type { CustomerOrder } from '@/features/customer-orders'
import type { SalesStock } from '../api/salesDispatch'
import type { MaterialResult } from '../api/materials'
import { deliverySheet } from './deliverySheet'
import FinishedStocksCard from './FinishedStocksCard.vue'

const props = defineProps<{ order: CustomerOrder }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const openItems = computed(() => props.order.items
  .map((item, index) => ({ ...item, lineNo: index + 1 }))
  .filter(item => item.quantity > item.delivered_quantity))
type OrderItem = (typeof openItems.value)[number]
type Line = { item: OrderItem; stock: SalesStock; quantity: number }
const stockItem = ref<OrderItem>()
const stockVisible = ref(false)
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
  let available = stock.quantity
  for (const line of lines.value) {
    if (line === editing) continue
    const count = Number.isSafeInteger(line.quantity) && line.quantity > 0 ? line.quantity : 0
    const sameStock = line.stock.stock_in_warehouse_id === stock.stock_in_warehouse_id
    if (sameStock) available -= count
    if (line.item.id !== id) continue
    if (sameStock || line.stock.product_code !== stock.product_code) return 0
    remaining -= count
  }
  return Math.max(0, Math.min(remaining, available))
}

const selected = ref(new Map<number, SalesStock>())
const selectedProduct = computed(() => selected.value.values().next().value?.product_code)
const otherLines = computed(() => lines.value.filter(line => line.item.id !== stockItem.value?.id))
const pendingCount = computed(() => stockItem.value ? stockItem.value.quantity - stockItem.value.delivered_quantity : 0)

function selectStock(item: OrderItem) {
  stockItem.value = item
  selected.value = new Map(lines.value.filter(line => line.item.id === item.id)
    .map(line => [line.stock.stock_in_warehouse_id, line.stock]))
  stockVisible.value = true
}

function available(stock: SalesStock) {
  let count = stock.quantity
  for (const line of otherLines.value) {
    if (line.stock.stock_in_warehouse_id === stock.stock_in_warehouse_id
      && Number.isSafeInteger(line.quantity) && line.quantity > 0) count -= line.quantity
  }
  return Math.max(0, Math.min(count, pendingCount.value))
}

function canSelect(stock: SalesStock) {
  return (!selectedProduct.value || stock.product_code === selectedProduct.value)
    && selected.value.size < pendingCount.value && selected.value.size + otherLines.value.length < 200
    && available(stock) > 0
}

function toggleStock(stock: SalesStock) {
  const id = stock.stock_in_warehouse_id
  if (selected.value.has(id)) selected.value.delete(id)
  else if (canSelect(stock)) selected.value.set(id, stock)
}

// 保留已编辑数量，按选择顺序分配，给后续每笔选中库存至少留一件。
const selection = computed<Line[]>(() => {
  const item = stockItem.value
  if (!item) return []
  let remaining = pendingCount.value
  const previous = new Map(lines.value.filter(line => line.item.id === item.id)
    .map(line => [line.stock.stock_in_warehouse_id, line.quantity]))
  return Array.from(selected.value.values(), (stock, index) => {
    const saved = previous.get(stock.stock_in_warehouse_id)
    const capacity = available(stock)
    const requested = saved && Number.isSafeInteger(saved) && saved > 0 ? saved : capacity
    const quantity = Math.min(requested, capacity, remaining - (selected.value.size - index - 1))
    remaining -= quantity
    return { item, stock, quantity }
  })
})
const selectionTotal = computed(() => selection.value.reduce((sum, line) => sum + line.quantity, 0))
const canConfirm = computed(() => selection.value.every(line => line.quantity > 0)
  && (selected.value.size > 0 || otherLines.value.length < lines.value.length))

function confirmStocks() {
  if (!canConfirm.value || !stockVisible.value || busy.value) return
  lines.value = [...otherLines.value, ...selection.value].sort((a, b) => a.item.lineNo - b.item.lineNo)
  stockVisible.value = false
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

function preview() {
  if (!lines.value.length || quantityError.value) return false
  return deliverySheet({
    no: '', customer: props.order.customer_name, orderNo: props.order.no, createdAt: new Date().toISOString(),
    items: openItems.value.flatMap(item => {
      const quantity = allocated.value.get(item.id)
      return quantity ? [{ lineNo: item.lineNo, code: item.customer_product_code, quantity }] : []
    }),
  })
}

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
  <ComplexFormDialog :model-value="true" title="销售出库" :preview="preview" :disabled="!lines.length || !!quantityError"
    @closed="emit('close')" size="lg" :busy="busy">
    <DialogSummary :items="{ 客户: order.customer_name, 客户单号: order.no }" />
    <DialogSection title="订单明细">
      <ElTable :data="openItems" row-key="id" empty-text="暂无未交明细">
        <ElTableColumn prop="lineNo" label="订单行" width="82" />
        <ElTableColumn prop="customer_product_code" label="客编" min-width="140" />
        <ElTableColumn prop="note" label="备注" />
        <ElTableColumn label="未交" width="100">
          <template #default="{ row }">{{ row.quantity - row.delivered_quantity }}</template>
        </ElTableColumn>
        <ElTableColumn label="本次划拨" width="110">
          <template #default="{ row }">{{ allocated.get(row.id) ?? 0 }}</template>
        </ElTableColumn>
        <ElTableColumn label="操作" width="108" fixed="right" class-name="table-actions" :show-overflow-tooltip="false">
          <template #default="{ row }">
            <ElButton link type="primary" :disabled="busy"
              @click="selectStock(row)">选择库存</ElButton>
          </template>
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
        <ElTableColumn width="76" class-name="table-actions" :show-overflow-tooltip="false"><template #default="{ $index }"><ElButton link type="danger" :disabled="busy" @click="lines.splice($index, 1)">移除</ElButton></template></ElTableColumn>
      </ElTable>
    </DialogSection>
    <ElAlert v-if="quantityError || error" :title="quantityError || error" type="error" :closable="false" />
    <template v-if="lines.length" #leading>已划拨 {{ allocated.size }} 条订单明细</template>
    <template #footer>
      <ElButton :loading="busy" :disabled="!lines.length || !!quantityError" type="primary" @click="save">确认开单</ElButton>
    </template>
  </ComplexFormDialog>
  <BaseDialog v-if="stockItem" v-model="stockVisible" title="成品库存" size="lg" @closed="stockItem = undefined">
    <FinishedStocksCard :order-no="order.no" :order-item-id="stockItem.id" :product-code="selectedProduct">
      <template #title>订单第 {{ stockItem.lineNo }} 行 · {{ stockItem.customer_product_code }}</template>
      <template #available="{ stock }">{{ available(stock) }}</template>
      <template #actions="{ stock }">
        <ElButton v-if="selected.has(stock.stock_in_warehouse_id)" link type="danger"
          @click="toggleStock(stock)">取消选择</ElButton>
        <ElButton v-else link type="primary" :disabled="!canSelect(stock)" @click="toggleStock(stock)">选择</ElButton>
      </template>
    </FinishedStocksCard>
    <template #leading>
      <span class="selection-count">已选 {{ selected.size }} 项 · {{ selectionTotal }} 件</span>
      <ElButton v-if="selected.size" link @click="selected.clear()">清空</ElButton>
    </template>
    <template #footer>
      <ElButton type="primary" :disabled="!canConfirm" @click="confirmStocks">确认选择</ElButton>
    </template>
  </BaseDialog>
</template>

<style scoped>
.selection-count { margin-right: auto; }
</style>
