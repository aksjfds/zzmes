<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { invalidateQueries } from '@/shared/api/queryReuse'
import { DialogSection, ComplexFormDialog } from '@/shared/dialog'
import { localFilter } from '@/shared/table/localFilter'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/app/stores/auth'
import { useRoute, useRouter } from 'vue-router'
import { getApiErrorDetail } from '@/shared/api/request'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { useTabRefresh } from '@/features/production-ui'
import { queryBoard, type BoardPlan } from '@/features/planning'
import PlanProductTree from './PlanProductTree.vue'
import { ProductionReportDialog } from '@/features/reports'

const route = useRoute()
const auth = useAuthStore()
const router = useRouter()
function queryId(value: unknown) {
  if (typeof value !== 'string' || !/^\d+$/.test(value)) return undefined
  const id = Number(value)
  return Number.isSafeInteger(id) && id > 0 ? id : undefined
}
// 离开看板时路由会清除定位参数，保留本页的定位和筛选。
const link = ref(route.query)
watch(() => route.query, query => {
  if (query.view === 'progress' && query.kind !== 'stocking' && (query.plan_no || query.order_no)) link.value = query
})
const focusPlanNo = computed(() => typeof link.value.plan_no === 'string' ? link.value.plan_no : undefined)
const orderNo = computed(() => typeof link.value.order_no === 'string' ? link.value.order_no : undefined)
const focusPlanItemId = computed(() => queryId(link.value.planItemId))
type ScheduleTarget = { startScheduling: () => void }
const productTrees = new Map<string, ScheduleTarget>()
let consumedSchedule: string | undefined
function registerProductTree(planNumber: string, planItemId: number, instance: unknown) {
  const key = productKey(planNumber, planItemId)
  if (instance && typeof instance === 'object' && 'startScheduling' in instance && typeof instance.startScheduling === 'function') {
    productTrees.set(key, instance as ScheduleTarget)
  } else productTrees.delete(key)
}
let revealTarget = focusPlanNo.value !== undefined
const revisionKey = ref(0)
const reportDialog = ref(false)
const plans = ref<BoardPlan[]>([])
const keyword = ref(''), page = ref(1), total = ref(0), loading = ref(false), error = ref('')
const expandedProducts = ref(new Set<string>())
function productKey(planNumber: string, planItemId: number) { return `${planNumber}:${planItemId}` }
function productAnchor(planNumber: string, planItemId: number) { return `progress-product-${planNumber}-${planItemId}` }
function toggleProduct(planNumber: string, planItemId: number) {
  const key = productKey(planNumber, planItemId), next = new Set(expandedProducts.value)
  if (next.has(key)) next.delete(key); else next.add(key)
  expandedProducts.value = next
}
const pageSize = 20
const requestBoard = useTabRefresh('progress', load)
let active = true, revision = 0
let loadedPage = 0
async function load() {
  const current = ++revision; loading.value = true; error.value = ''
  try {
    const beforeNo = page.value === loadedPage + 1 ? plans.value.at(-1)?.no : undefined
    const params = { page: page.value, before_no: beforeNo, plan_no: focusPlanNo.value, order_no: orderNo.value }
    const result = await queryBoard(params)
    if (!active || current !== revision) return
    loadedPage = page.value
    revisionKey.value++
    plans.value = result.data; total.value = result.total
    const visible = new Set(result.data.flatMap(plan => plan.items.map(item => productKey(plan.no, item.id))))
    expandedProducts.value = new Set([...expandedProducts.value].filter(key => visible.has(key)))
    const planNumber = focusPlanNo.value, planItemId = focusPlanItemId.value
    if (revealTarget && planNumber && planItemId && visible.has(productKey(planNumber, planItemId))) {
      revealTarget = false
      expandedProducts.value = new Set([...expandedProducts.value, productKey(planNumber, planItemId)])
      await nextTick()
      if (active && current === revision) {
        document.getElementById(productAnchor(planNumber, planItemId))?.scrollIntoView({ block: 'nearest' })
        const intent = typeof link.value.schedule === 'string' ? link.value.schedule : undefined
        if (intent && intent !== consumedSchedule) {
          const target = productTrees.get(productKey(planNumber, planItemId))
          if (target) { consumedSchedule = intent; target.startScheduling() }
        }
      }
    }
    if (page.value > 1 && total.value <= (page.value - 1) * pageSize) { page.value = Math.max(1, Math.ceil(total.value / pageSize)); await load() }
  } catch (cause) {
    if (!active || current !== revision) return
    error.value = getApiErrorDetail(cause)?.message || '生产看板加载失败'
    if (loadedPage !== page.value) {
      loadedPage = 0
      plans.value = []
    }
  }
  finally { if (active && current === revision) loading.value = false }
}
function showAllOrders() {
  link.value = {}
  keyword.value = ''
  void router.replace({ query: { ...route.query, order_no: undefined, plan_no: undefined, planItemId: undefined, schedule: undefined } })
}
watch([focusPlanNo, orderNo, focusPlanItemId, () => link.value.schedule], ([planNumber]) => {
  loadedPage = 0
  plans.value = []
  total.value = 0
  if (planNumber) keyword.value = ''
  revealTarget = planNumber !== undefined
  page.value = 1
  expandedProducts.value = new Set()
  requestBoard()
})
onMounted(requestBoard)
onBeforeUnmount(() => { active = false; revision++; productTrees.clear() })
const localPlans = computed(() => localFilter(plans.value, keyword.value,
  ['no', 'source_plan_no', 'product_code', 'product_name', 'item_code', 'item_name']))
</script>
<template>
  <SearchFilters v-model:search="keyword" placeholder="计划号 / 产品 / 配件" aria-label="生产计划搜索">
    <div class="search-actions">
      <RefreshButton :loading="loading" @refresh="invalidateQueries(); load()" />
      <ElButton v-if="auth.hasPermission('plan:report-export')" :disabled="loading" @click="reportDialog = true">导出报表</ElButton>
      <ElButton v-if="focusPlanNo || orderNo" @click="showAllOrders">全部计划</ElButton>
    </div>
  </SearchFilters>
  <LoadErrorAlert :message="error" :loading="loading" @retry="load" />
  <div v-loading="loading" class="progress-content">
    <ElEmpty v-if="!loading && !error && !localPlans.length" description="暂无生产任务" />
    <div class="plan-cards">
      <DataTableCard v-for="plan in localPlans" :key="plan.no">
        <template #title>{{ plan.no }}</template>
        <template #summary>
          <span class="plan-customer">{{ plan.customer_name }}<template v-if="plan.source_plan_no">　来源计划 {{ plan.source_plan_no }}</template></span>
        </template>
        <div class="route-list"><PlanProductTree v-for="item in plan.items" :ref="instance => registerProductTree(plan.no, item.id, instance)" :key="`${revisionKey}-${item.id}`" :id="productAnchor(plan.no, item.id)" :product="item" :plan="plan" @saved="plan.revision = $event" :expanded="expandedProducts.has(productKey(plan.no, item.id))" @toggle="toggleProduct(plan.no, item.id)" /></div>
      </DataTableCard>
    </div>
  </div>
  <ElPagination v-model:current-page="page" :page-size="pageSize" :total="total" @current-change="load" layout="prev, pager, next, total" />
  <ComplexFormDialog v-model="reportDialog" title="导出报表" size="lg" cancel-text="关闭">
    <DialogSection title="报表范围">
      <ProductionReportDialog in-dialog :initial-plan-no="keyword || focusPlanNo" />
    </DialogSection>
  </ComplexFormDialog>

</template>
<style scoped>

.route-list { display: grid; grid-template-columns: minmax(0,1fr); gap: 12px; }
.progress-content { margin-top: 24px; min-height: 80px; }
.plan-cards { display: grid; gap: 24px; min-width: 0; }
.plan-customer { display: block; margin-top: 6px; color: var(--erp-text-secondary); font-size: 13px; }
.el-pagination { margin-top: 24px; max-width: 100%; overflow-x: auto; }

</style>
