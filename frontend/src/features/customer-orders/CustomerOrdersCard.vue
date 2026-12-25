<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { invalidateQueries } from '@/api/queryReuse'
import { useSearchTerm } from '@/shared/table/useSearchTerm'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import { useConfirm } from '@/shared/dialog'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { useTableTimeSort } from '@/shared/table/useTableTimeSort'
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/api/request'
import { useAuthStore } from '@/stores/auth'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import CustomerOrderCreateDialog from './CustomerOrderCreateDialog.vue'
import { changeOrderStatus, type OrderAction, queryOrders, orderStatusLabels, type OrderStatus, type CustomerOrder } from './api'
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
const emit = defineEmits<{ loaded: [orders: CustomerOrder[]]; changed: []; created: [] }>()
function orderSaved(created: boolean) {
  if (created) emit('created')
  void load()
}
const auth = useAuthStore()
const rows = ref<CustomerOrder[]>([]), page = ref(1), total = ref(0), keyword = ref('')
const term = useSearchTerm(keyword)
const { timeQuery, onTimeSort } = useTableTimeSort(search)
const loading = ref(false), error = ref(''), editing = ref(false)
let active = true, revision = 0

async function load() {
  const current = ++revision; loading.value = true; error.value = ''
  try {
    const result = await queryOrders(page.value, {
      search: term.value, order_no: focusedOrderNo.value, status: statusFilter.value, ...timeQuery.value,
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
let locating = false
function search() {
  if (locating) return
  focusedOrderNo.value = undefined
  page.value = 1; void load()
}
watch([term, statusFilter, timeQuery], search, { flush: 'sync' })
function locateOrder() {
  if (!props.focusOrder) return
  locating = true
  keyword.value = ''
  statusFilter.value = undefined
  locating = false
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
      <template #actions><ElButton v-if="focusedOrderNo" @click="search">返回列表</ElButton><RefreshButton :loading="loading" @refresh="invalidateQueries(); load()" /><ElButton v-if="auth.hasPermission('order:add')" type="primary" @click="editDraft()">录入订单</ElButton></template>
      <template #before-filters><LoadErrorAlert :message="error" :loading="loading" @retry="load" /><slot name="feedback" /></template>
      <template #filters>
        <ElFormItem>
          <ElSelect v-model="statusFilter" placeholder="订单状态" clearable>
            <ElOption v-for="(label, value) in orderStatusLabels" :key="value" :label="label" :value="value" />
          </ElSelect>
        </ElFormItem>
      </template>
      <ResizableTable width-key="sales.customer-orders" @sort-change="onTimeSort" :data="rows" row-key="no"
        :row-expandable="(order: CustomerOrder) => order.items.length > 0"
        :expand-row-keys="focusedOrderNo ? [focusedOrderNo] : undefined"
        highlight-current-row :current-row-key="focusedOrderNo" v-loading="loading">
        <ElTableColumn type="expand" width="46">
          <template #default="{ row: order }">
            <div class="order-lines">
              <ElTable :data="order.items" row-key="id">
                <ElTableColumn type="index" label="订单行" width="90" />
                <ElTableColumn label="客编" min-width="160">
                  <template #default="{ row }">
                    <TableIdentity :primary="row.customer_product_code" :secondary="row.note" />
                  </template>
                </ElTableColumn>
                <ElTableColumn v-if="$slots['product-plans']" label="生产计划" min-width="245">
                  <template #default="{ row }">
                    <slot name="product-plans" :order="order" :product="row" />
                  </template>
                </ElTableColumn>
                <ElTableColumn label="已发货 / 订单数" min-width="160" align="right">
                  <template #default="{ row }">
                    <QuantityPair :actual="row.delivered_quantity" :total="row.quantity" />
                  </template>
                </ElTableColumn>
              </ElTable>
            </div>
          </template>
        </ElTableColumn>
        <ElTableColumn label="客户单号" min-width="180">
          <template #default="{ row }">
            <TableIdentity :primary="row.no" :secondary="row.upstream_no ? '上游单号 ' + row.upstream_no : ''" />
          </template>
        </ElTableColumn>
        <ElTableColumn prop="customer_name" label="客户" min-width="155" />
        <ElTableColumn sortable="custom" prop="order_date" label="订单日期" width="125" />
        <ElTableColumn sortable="custom" prop="delivery_date" label="交货日期" width="125" />
        <ElTableColumn label="状态" width="96">
          <template #default="{ row }">
            <ElTag :type="statusColors[(row as CustomerOrder).status]" size="small">
              {{ orderStatusLabels[(row as CustomerOrder).status] }}
            </ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn v-if="rows.some(order => order.note)" prop="note" label="备注" min-width="140" />
        <ElTableColumn v-if="$slots['order-actions'] || auth.hasPermission(['order:edit', 'order:publish', 'order:cancel', 'order:close'])" label="操作" width="220" fixed="right" class-name="table-actions" :show-overflow-tooltip="false">
          <template #default="{ row }">
            <template v-if="row.status === 'draft'">
              <ElButton v-if="auth.hasPermission('order:edit')" link type="primary" :disabled="changing || loading" @click="editDraft(row)">编辑</ElButton>
              <ElButton v-if="auth.hasPermission('order:publish')" link type="primary" :disabled="changing || loading" @click="changeStatus(row, 'publish')">发布</ElButton>
            </template>
            <slot v-if="row.status === 'published'" name="order-actions" :order="row" />
            <ElButton v-if="auth.hasPermission('order:cancel') && (row.status === 'draft' || row.status === 'published')" link type="danger"
              :disabled="changing || loading" @click="changeStatus(row, 'cancel')">取消</ElButton>
            <ElButton v-if="auth.hasPermission('order:close') && (row.status === 'published' || row.status === 'completed')" link type="warning"
              :disabled="changing || loading" @click="changeStatus(row, 'close')">结单</ElButton>
          </template>
        </ElTableColumn>
      </ResizableTable>
      <ElPagination v-model:current-page="page" :total="Math.min(total, 5000)" @current-change="load" :page-size="50" layout="prev, pager, next, total" />
      <p v-if="total > 5000">共 {{ total }} 条，仅显示前 100 页，请缩小范围。</p>
    </DataTableCard>
    <CustomerOrderCreateDialog v-model="editing" :draft="draft" @saved="orderSaved" />
</template>

<style scoped>
.order-lines { padding: 12px 20px; }
</style>
