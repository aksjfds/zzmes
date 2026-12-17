<script setup lang="ts">
import { orderStatusLabels } from '@/features/customer-orders'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { queryOrderProgress, queryProductionProgress, type ProgressOrder, type ProgressPlan } from '../api/progress'
import { usePage } from '../api/usePage'
import ProductProgressTree from './ProductProgressTree.vue'
import PagedTableCard from './PagedTableCard.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const props = defineProps<{ view: 'stocking' | 'orders' }>()
const keyword = ref(String((props.view === 'orders' ? route.query.order_no : route.query.plan_no) ?? ''))
const status = ref<ProgressPlan['status']>()
const page = usePage<ProgressPlan | ProgressOrder>((cursor, pageNumber) => {
  const beforeNo = typeof cursor === 'string' ? cursor : undefined
  const term = keyword.value.trim() || undefined
  return props.view === 'orders' ? queryOrderProgress(term, beforeNo, pageNumber)
    : queryProductionProgress(props.view, { plan_no: term, status: status.value, page_number: pageNumber }, beforeNo)
}, [keyword, status], 20)
const plans = computed(() => page.rows.value.filter((row): row is ProgressPlan => 'items' in row))
const orders = computed(() => page.rows.value.filter((row): row is ProgressOrder => 'plan_count' in row))

</script>

<template>
  <PagedTableCard :page="page" v-model:search="keyword" :title="view === 'orders' ? '订单汇总' : '备料计划'"
    :search-placeholder="view === 'orders' ? '完整客户单号' : '完整计划号'">
    <template v-if="view === 'stocking'" #filters>
      <ElSelect v-model="status" clearable placeholder="全部状态" style="width: 134px" aria-label="计划状态">
        <ElOption label="已发布" value="published" />
        <ElOption label="已完成" value="completed" />
      </ElSelect>
    </template>
    <div v-loading="page.loading.value">
      <ResizableTable v-if="view === 'orders'" width-key="progress.orders" :data="orders" row-key="order_no" empty-text="暂无关联已发布或已完成计划的订单">
        <ElTableColumn prop="order_no" label="客户单号" min-width="150" />
        <ElTableColumn prop="customer_name" label="客户" min-width="155" />
        <ElTableColumn prop="order_date" label="订单日期" width="125" />
        <ElTableColumn prop="delivery_date" label="交货日期" width="125" />
        <ElTableColumn label="状态" width="88">
          <template #default="{ row }">{{ orderStatusLabels[(row as ProgressOrder).status] }}</template>
        </ElTableColumn>
        <ElTableColumn prop="plan_count" label="计划单数" width="100" />
        <ElTableColumn prop="planned_quantity" label="计划数量" min-width="105" />
        <ElTableColumn prop="completed_quantity" label="合格实收" min-width="105" />
        <ElTableColumn label="操作" width="105">
          <template #default="{ row }"><ElButton link type="primary" @click="router.push({ query: { view: 'progress', order_no: row.order_no } })">查看计划</ElButton></template>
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
            <ElButton v-if="auth.hasPermission('plan:schedule') && plan.status === 'published'" link type="primary"
              @click="router.push({ query: { view: 'schedule', kind: plan.kind, plan_no: plan.no } })">查看排产</ElButton>
          </header>
          <ProductProgressTree v-for="item in plan.items" :key="item.id" :item="item" />
        </article>
      </template>
    </div>
  </PagedTableCard>
</template>

<style scoped>
article { margin-bottom: 18px; border: 1px solid var(--erp-border); border-radius: 10px; overflow: hidden; }
header { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; background: var(--erp-surface-muted); padding: 14px 18px; overflow-wrap: anywhere; }
header span { color: var(--erp-text-muted); font-size: 14px; }
</style>
