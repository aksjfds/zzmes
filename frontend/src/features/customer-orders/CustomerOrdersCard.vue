<script setup lang="ts">
import { useConfirm } from '@/shared/dialog'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { useTableTimeSort } from '@/shared/table/useTableTimeSort'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/api/request'
import { useAuthStore } from '@/stores/auth'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import CustomerOrderCreateDialog from './CustomerOrderCreateDialog.vue'
import { changeOrderStatus, type OrderAction, queryOrders, orderStatusLabels, type OrderStatus, type CustomerOrder, type OrderProduct } from './api'
const confirmAction = useConfirm()
const props = defineProps<{ refreshVersion?: number; focusOrder?: { orderNo: string } }>()
const statusColors = {
  draft: 'info', published: 'primary', cancelled: 'danger', completed: 'success', closed: 'info',
} as const
const statusFilter = ref<OrderStatus>()
const draft = ref<CustomerOrder>()
const changing = ref(false)
const actionLabels = { publish: '发布', cancel: '取消订单', close: '结单' }
const prompts = {
  publish: '发布后订单锁定，可创建计划和销售出库。',
  cancel: '取消后不能新建或发布计划、开单或确认出库。已出库记录保留。',
  close: '结单后不能新建或发布计划、开单或确认出库。',
}

function editDraft(order?: CustomerOrder) {
  draft.value = order
  editing.value = true
}

async function changeStatus(order: CustomerOrder, action: OrderAction) {
  if (changing.value) return
  const label = actionLabels[action]
  changing.value = true
  try {
    const confirmed = await confirmAction({
      title: `${label} · ${order.no}`, message: prompts[action], confirmText: label,
      type: action === 'cancel' ? 'danger' : 'warning',
      submit: async () => {
        const updated = await changeOrderStatus(order, action)
        ElMessage.success(`订单 ${order.no} ${updated.status === 'cancelled' ? '已取消' : orderStatusLabels[updated.status]}`)
      },
    })
    if (confirmed && active) {
      emit('changed')
      await load()
    }
  } finally { changing.value = false }
}
const focusedOrderNo = ref<string>()
const card = ref<{ $el: HTMLElement }>()
const emit = defineEmits<{ loaded: [orders: CustomerOrder[]]; changed: [] }>()
const auth = useAuthStore()
const rows = ref<CustomerOrder[]>([]), page = ref(1), total = ref(0), keyword = ref('')
const { timeQuery, onTimeSort } = useTableTimeSort(search)
type OrderRow = { key: string; order: CustomerOrder; product?: OrderProduct; lineNo?: number; children?: OrderRow[] }
const tableRows = computed<OrderRow[]>(() => rows.value.map(order => ({
  key: `order:${order.no}`, order,
  children: order.items.map((product, index) => ({ lineNo: index + 1, key: `item:${product.id}`, order, product })),
})))
const loading = ref(false), error = ref(''), editing = ref(false)
let active = true, revision = 0

async function load() {
  const current = ++revision; loading.value = true; error.value = ''
  try {
    const result = await queryOrders(page.value, {
      search: keyword.value.trim(), order_no: focusedOrderNo.value, status: statusFilter.value, ...timeQuery.value,
    })
    if (!active || current !== revision) return
    if (!result.data.length && page.value > 1 && result.total <= (page.value - 1) * 50) {
      page.value = Math.max(1, Math.ceil(result.total / 50)); await load(); return
    }
    rows.value = result.data; total.value = result.total
    emit('loaded', result.data)
    if (focusedOrderNo.value) {
      await nextTick()
      if (active && current === revision) card.value?.$el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  } catch (cause) {
    if (!active || current !== revision) return
    rows.value = []
    total.value = 0
    emit('loaded', [])
    error.value = getApiErrorDetail(cause)?.message || '客户订单加载失败'
  }
  finally { if (active && current === revision) loading.value = false }
}
function search() {
  focusedOrderNo.value = undefined
  page.value = 1; void load()
}
watch([keyword, statusFilter, timeQuery], search, { flush: 'sync' })
function locateOrder() {
  if (!props.focusOrder) return
  keyword.value = ''
  statusFilter.value = undefined
  focusedOrderNo.value = props.focusOrder.orderNo
  page.value = 1
  void load()
}
watch(() => props.focusOrder, locateOrder)
onMounted(() => { if (props.focusOrder) locateOrder(); else void load() })
watch(() => props.refreshVersion, load)
onBeforeUnmount(() => { active = false; revision++ })

</script>
<template>
    <DataTableCard ref="card" v-model:search="keyword" search-placeholder="客户单号 / 客户 / 客编" :search-loading="loading">
      <template #title>客户订单</template>
      <template #actions><ElButton v-if="focusedOrderNo" @click="search">返回列表</ElButton><ElButton :loading="loading" @click="load">刷新</ElButton><ElButton v-if="auth.hasPermission('order:add')" type="primary" @click="editDraft()">录入订单</ElButton></template>
      <template #before-filters><LoadErrorAlert :message="error" :loading="loading" @retry="load" /><slot name="feedback" /></template>
      <template #filters>
        <ElFormItem>
          <ElSelect v-model="statusFilter" placeholder="订单状态" clearable>
            <ElOption v-for="(label, value) in orderStatusLabels" :key="value" :label="label" :value="value" />
          </ElSelect>
        </ElFormItem>
      </template>
      <ResizableTable width-key="sales.customer-orders" @sort-change="onTimeSort" :data="tableRows" row-key="key" :expand-row-keys="focusedOrderNo ? [`order:${focusedOrderNo}`] : undefined"
        highlight-current-row :current-row-key="focusedOrderNo ? `order:${focusedOrderNo}` : undefined" v-loading="loading">
        <ElTableColumn label="客户单号" width="180">
          <template #default="{ row }">
            <slot v-if="row.product" name="product-plans" :line-no="row.lineNo" :order="row.order" :product="row.product" />
            <template v-else-if="!row.product">
              {{ row.order.no }}
            </template>
          </template>
        </ElTableColumn>
        <ElTableColumn label="状态" width="96">
          <template #default="{ row }">
            <ElTag v-if="!row.product" :type="statusColors[(row as OrderRow).order.status]" size="small">
              {{ orderStatusLabels[(row as OrderRow).order.status] }}
            </ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn label="客户/客编" min-width="190">
          <template #default="{ row }">{{ row.product ? row.product.customer_product_code : row.order.customer_name }}</template>
        </ElTableColumn>
        <ElTableColumn label="订单数" width="100"><template #default="{ row }">{{ row.product?.quantity }}</template></ElTableColumn>
        <ElTableColumn label="已交货" width="100"><template #default="{ row }">{{ row.product?.delivered_quantity }}</template></ElTableColumn>
        <ElTableColumn label="未交货" width="100"><template #default="{ row }">{{ row.product && row.product.quantity - row.product.delivered_quantity }}</template></ElTableColumn>
        <ElTableColumn sortable="custom" prop="order.order_date" label="下单日期" width="120"><template #default="{ row }">{{ row.product ? '' : row.order.order_date }}</template></ElTableColumn>
        <ElTableColumn sortable="custom" prop="order.delivery_date" label="交货日期" width="120"><template #default="{ row }">{{ row.product ? '' : row.order.delivery_date }}</template></ElTableColumn>
        <ElTableColumn label="备注" min-width="160"><template #default="{ row }">{{ row.product ? row.product.note : row.order.note }}</template></ElTableColumn>
        <ElTableColumn v-if="$slots['order-actions'] || auth.hasPermission(['order:add', 'order:close'])" label="操作" width="220">
          <template #default="{ row }">
            <template v-if="!row.product">
              <template v-if="row.order.status === 'draft' && auth.hasPermission('order:add')">
                <ElButton link type="primary" :disabled="changing || loading" @click="editDraft(row.order)">编辑</ElButton>
                <ElButton link type="primary" :disabled="changing || loading" @click="changeStatus(row.order, 'publish')">发布</ElButton>
              </template>
              <slot v-if="row.order.status === 'published'" name="order-actions" :order="row.order" />
              <template v-if="auth.hasPermission('order:close')">
                <ElButton v-if="row.order.status === 'draft' || row.order.status === 'published'" link type="danger"
                  :disabled="changing || loading" @click="changeStatus(row.order, 'cancel')">取消</ElButton>
                <ElButton v-if="row.order.status === 'published' || row.order.status === 'completed'" link type="warning"
                  :disabled="changing || loading" @click="changeStatus(row.order, 'close')">结单</ElButton>
              </template>
            </template>
          </template>
        </ElTableColumn>
      </ResizableTable>
      <ElPagination v-model:current-page="page" :total="Math.min(total, 5000)" @current-change="load" :page-size="50" layout="prev, pager, next, total" />
      <p v-if="total > 5000">共 {{ total }} 条，仅显示前 100 页，请缩小范围。</p>
    </DataTableCard>
    <CustomerOrderCreateDialog v-model="editing" :draft="draft" @saved="load" />
</template>
