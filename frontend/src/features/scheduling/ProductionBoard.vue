<script setup lang="ts">
import { useSearchTerm } from '@/shared/table/useSearchTerm'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import { orderStatusLabels } from '@/features/orders'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/app/stores/auth'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import {
  queryOrderProgress,
  queryProductionProgress,
  type ProgressOrder,
  type ProgressPlan,
  OrderPlanDialog,
} from '@/features/planning'
import { usePage, PagedTableCard } from '@/features/production-ui'
import ProductProgressTree from './ProductProgressTree.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const props = defineProps<{ view: 'stocking' | 'orders' }>()
const linked = props.view === route.query.view || (props.view === 'stocking' && route.query.kind === 'stocking')
const keyword = ref(linked ? String((props.view === 'orders' ? route.query.order_no : route.query.plan_no) ?? '') : '')
const term = useSearchTerm(keyword)
const status = ref<ProgressPlan['status']>()
const page = usePage<ProgressPlan | ProgressOrder>((cursor, pageNumber) => {
  const beforeNo = typeof cursor === 'string' ? cursor : undefined
  const query = term.value || undefined
  return props.view === 'orders' ? queryOrderProgress(query, beforeNo, pageNumber)
    : queryProductionProgress(props.view, { plan_no: query, status: status.value, page_number: pageNumber }, beforeNo)
}, [term, status], 20, props.view)
const plans = computed(() => page.rows.value.filter((row): row is ProgressPlan => 'items' in row))
const orders = computed(() => page.rows.value.filter((row): row is ProgressOrder => 'plan_nos' in row))

const selectedPlan = ref('')
</script>

<template>
  <PagedTableCard :page="page" v-model:search="keyword" :title="view === 'orders' ? '客户订单' : '备料计划'"
    :search-placeholder="view === 'orders' ? '完整客户单号' : '完整计划号'">
    <template v-if="view === 'stocking'" #filters>
      <ElSelect v-model="status" clearable placeholder="全部状态" aria-label="计划状态">
        <ElOption label="已发布" value="published" />
        <ElOption label="已完成" value="completed" />
      </ElSelect>
    </template>
    <div v-loading="page.loading.value">
      <ResizableTable v-if="view === 'orders'" width-key="progress.orders" :data="orders" row-key="order_no" empty-text="暂无关联已发布或已完成计划的订单">
        <ElTableColumn type="expand" width="46">
          <template #default="{ row: order }">
            <div class="order-lines">
              <ElTable stripe :data="order.lines" row-key="order_line_no">
                <ElTableColumn prop="order_line_no" label="订单行" width="90" />
                <ElTableColumn prop="customer_product_code" label="客编" min-width="160" />
                <ElTableColumn label="生产计划" min-width="210">
                  <template #default="{ row }">
                    <div v-for="no in row.plan_nos" :key="no" class="order-plan">
                      <ElButton v-if="auth.hasPermission('plan:progress')" link type="primary" @click.stop="selectedPlan = no">{{ no }}</ElButton>
                      <span v-else>{{ no }}</span>
                      <span>{{ row.plan_quantities[no].toLocaleString('zh-CN') }} 件</span>
                      <ElTag v-if="row.source_plan_nos?.[no]" size="small" type="info">补料</ElTag>
                    </div>
                    <span v-if="!row.plan_nos.length">—</span>
                  </template>
                </ElTableColumn>
                <ElTableColumn label="已发货 / 订单数" min-width="160" align="right">
                  <template #default="{ row }"><QuantityPair :actual="row.delivered_quantity" :total="row.quantity" /></template>
                </ElTableColumn>
              </ElTable>
            </div>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="order_no" label="客户单号" min-width="150" />
        <ElTableColumn prop="customer_name" label="客户" min-width="155" />
        <ElTableColumn prop="order_date" label="订单日期" width="125" />
        <ElTableColumn prop="delivery_date" label="交货日期" width="125" />
        <ElTableColumn label="状态" width="88">
          <template #default="{ row }">
            <ElTag size="small" :type="row.status === 'completed' ? 'success' : row.status === 'published' ? 'primary' : 'info'">
              {{ orderStatusLabels[(row as ProgressOrder).status] }}
            </ElTag>
          </template>
        </ElTableColumn>
      </ResizableTable>
      <template v-else>
        <ElEmpty v-if="!page.loading.value && !page.error.value && !plans.length" description="无匹配计划" />
        <article v-for="plan in plans" :key="JSON.stringify([plan.kind, plan.no])">
          <header>
            <strong>{{ plan.no }}</strong>
            <ElTag :type="plan.status === 'completed' ? 'success' : 'primary'">{{ plan.status === 'completed' ? '已完成' : '已发布' }}</ElTag>
            <span v-if="plan.order_no">客户单号 {{ plan.order_no }}</span>
            <span>{{ plan.note }}</span>
            <ElButton v-if="auth.hasPermission('plan:tasks') && auth.hasPermission('plan:schedule') && plan.status === 'published'" link type="primary"
              @click="router.push({ query: { view: 'schedule', kind: plan.kind, plan_no: plan.no } })">查看排产</ElButton>
          </header>
          <ProductProgressTree v-for="item in plan.items" :key="item.id" :item="item" />
        </article>
      </template>
    </div>
  </PagedTableCard>
  <OrderPlanDialog v-if="selectedPlan" :plan-no="selectedPlan" progress @closed="selectedPlan = ''" />
</template>

<style scoped>
.order-plan { display: flex; justify-content: center; align-items: center; gap: 8px; flex-wrap: wrap; }
.order-plan + .order-plan { margin-top: 4px; }
.order-lines { padding: 12px 20px; }
article { margin-bottom: 18px; border: 1px solid var(--erp-border); border-radius: 10px; overflow: hidden; }
header { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; background: var(--erp-surface-muted); padding: 14px 18px; overflow-wrap: anywhere; }
header span { color: var(--erp-text-muted); font-size: 14px; }
</style>
