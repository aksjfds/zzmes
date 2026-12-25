<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { CustomerOrdersCard, type CustomerOrder } from '@/features/customer-orders'
import { PLAN_PERMISSIONS } from '@/permission/constants'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/shared/layout/PageHeader.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { getApiErrorDetail } from '@/api/request'
import { queryOrderPlanLinks, type OrderPlanLink } from '../api/plans'
import ProductionPlansCard from '../components/ProductionPlansCard.vue'
import PlanEditor from '../components/PlanEditor.vue'

const auth = useAuthStore()
const canViewProduction = auth.hasPermission(PLAN_PERMISSIONS.view)
const canViewOrders = canViewProduction && auth.hasPermission('order:view')
const tab = ref(canViewOrders ? 'orders' : canViewProduction ? 'production' : 'stock')
const creating = ref<CustomerOrder>()
const plansRefreshVersion = ref(0)
const orderVersion = ref(0), productionVersion = ref(0)
watch([tab, plansRefreshVersion], () => {
  if (tab.value === 'orders') orderVersion.value = plansRefreshVersion.value
  if (tab.value === 'production') productionVersion.value = plansRefreshVersion.value
})
const stockRefreshVersion = ref(0), stockCreating = ref(false)
function stockCreated() {
  stockCreating.value = false
  stockRefreshVersion.value++
}
const focusPlan = ref<{ planNo: string; planItemId: number }>()
const focusOrder = ref<{ orderNo: string }>()
const planLinks = ref<OrderPlanLink[]>([])
const linksLoading = ref(false), linksError = ref('')
let visibleOrders: CustomerOrder[] = []
let linksRequest: AbortController | undefined
const linksByProduct = computed(() => {
  const grouped = new Map<string, OrderPlanLink[]>()
  for (const link of planLinks.value) {
    const key = `${link.order_no}:${link.order_item_id}`
    const links = grouped.get(key) || []
    links.push(link)
    grouped.set(key, links)
  }
  return grouped
})

async function loadLinks() {
  linksRequest?.abort()
  const current = new AbortController()
  linksRequest = current
  planLinks.value = []
  linksError.value = ''; linksLoading.value = true
  try {
    if (!visibleOrders.length) { planLinks.value = []; return }
    const result = await queryOrderPlanLinks(visibleOrders.map(order => order.no), current.signal)
    if (!current.signal.aborted) planLinks.value = result
  } catch (cause) {
    if (!current.signal.aborted) linksError.value = getApiErrorDetail(cause)?.message || '关联计划加载失败'
  } finally { if (!current.signal.aborted) linksLoading.value = false }
}

function ordersLoaded(orders: CustomerOrder[]) {
  visibleOrders = orders
  void loadLinks()
}

function showPlan(link: OrderPlanLink) {
  focusPlan.value = { planNo: link.plan_no, planItemId: link.item_id }
  tab.value = 'production'
}
function showOrder(orderNo: string) {
  focusOrder.value = { orderNo }
  tab.value = 'orders'
}

function planCreated() {
  creating.value = undefined
  plansRefreshVersion.value++
}

function createPlan(order: CustomerOrder) {
  if (order.status !== 'published' || !order.items.length || !auth.hasPermission(PLAN_PERMISSIONS.add)) return
  creating.value = order
}
onBeforeUnmount(() => linksRequest?.abort())
</script>

<template>
  <main class="plans-page">
    <PageHeader section-name="计划管理" page-title="生产计划" />
    <ElTabs v-model="tab" class="workspace-tabs">
      <ElTabPane v-if="canViewOrders" label="客户订单" name="orders" lazy>
        <CustomerOrdersCard :focus-order="focusOrder" :refresh-version="orderVersion" @loaded="ordersLoaded">
          <template #feedback><LoadErrorAlert :message="linksError" :loading="linksLoading" @retry="loadLinks" /></template>
          <template #product-plans="{ order, product }">
            <span v-if="linksLoading">加载中</span>
            <div v-else class="plan-links">
              <div v-for="link in linksByProduct.get(`${order.no}:${product.id}`) || []" :key="link.item_id">
                <ElButton link type="primary" @click="showPlan(link)">{{ link.plan_no }}</ElButton>
                <span class="plan-quantity">{{ link.quantity.toLocaleString('zh-CN') }} 件</span>
                <ElTag v-if="link.source_plan_no" size="small" type="info">补料</ElTag>
                <ElTag v-if="link.frozen" type="primary" size="small">已冻结</ElTag>
              </div>
              <span v-if="!linksByProduct.has(`${order.no}:${product.id}`)">—</span>
            </div>
          </template>
          <template v-if="auth.hasPermission(PLAN_PERMISSIONS.add)" #order-actions="{ order }">
            <ElButton link type="primary" :disabled="order.status !== 'published' || !order.items.length" @click="createPlan(order)">创建计划</ElButton>
          </template>
        </CustomerOrdersCard>
      </ElTabPane>
      <ElTabPane v-if="canViewProduction" label="生产计划" name="production" lazy><ProductionPlansCard :refresh-version="productionVersion" :focus="focusPlan" @show-order="showOrder" @changed="plansRefreshVersion++" /></ElTabPane>
      <ElTabPane v-if="auth.hasPermission(PLAN_PERMISSIONS.preparationView)" label="备料计划" name="stock" lazy>
        <ProductionPlansCard kind="stocking" :refresh-version="stockRefreshVersion" @changed="stockRefreshVersion++">
          <template #actions><ElButton v-if="auth.hasPermission(PLAN_PERMISSIONS.preparationAdd)" type="primary" @click="stockCreating = true">创建计划</ElButton></template>
        </ProductionPlansCard>
      </ElTabPane>
    </ElTabs>
    <PlanEditor v-if="creating" :key="creating.no" :order="creating" @close="creating = undefined" @saved="planCreated" />
    <PlanEditor v-if="stockCreating" @close="stockCreating = false" @saved="stockCreated" />
  </main>
</template>

<style scoped>
.plans-page { padding: 32px; background: var(--erp-bg); min-width: 0; }
.plan-links { display: grid; justify-items: start; gap: 4px; }
.plan-links > div { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.plan-quantity { white-space: nowrap; }
.plan-links :deep(.el-button) { margin: 0; }
@media (max-width: 760px) { .plans-page { padding: 24px 16px; } }
</style>
