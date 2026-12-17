<script setup lang="ts">
import { DetailDialog, useConfirm } from '@/shared/dialog'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { PLAN_PERMISSIONS } from '@/permission/constants'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { usePage } from '../api/usePage'
import PageControls from './PageControls.vue'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { queryPlans, queryPlan, usePlanCommands } from '../api/plans'
import type { PlanAction, PlanItem, PlanKind, PlanStatus, ProductionPlan } from '../domain/types'
import ProductionDocumentPrintDialog from './ProductionDocumentPrintDialog.vue'
import PlanEditor from './PlanEditor.vue'
import PlanProductDesign from './PlanProductDesign.vue'

const confirmAction = useConfirm()
const props = withDefaults(defineProps<{
  refreshVersion: number
  focus?: { planNo: string; planItemId: number }
  kind?: PlanKind
}>(), { kind: 'production' })
const emit = defineEmits<{ changed: []; showOrder: [orderNo: string] }>()
const auth = useAuthStore()
const router = useRouter()
const boardSchedule = computed(() => props.kind === 'production' && auth.hasPermission('plan:progress'))
const commands = usePlanCommands()
const title = computed(() => props.kind === 'stocking' ? '备料计划' : '生产计划')
const statusLabels = { draft: '草稿', published: '已发布', cancelled: '已取消', completed: '已完成' }
const actions: Record<PlanAction, { label: string; status: PlanStatus; grant: string }> = {
  publish: { label: '发布', status: 'draft', grant: PLAN_PERMISSIONS.confirm },
  cancel: { label: '取消计划', status: 'draft', grant: PLAN_PERMISSIONS.cancel },
  withdraw: { label: '撤回发布', status: 'published', grant: PLAN_PERMISSIONS.unconfirm },
  complete: { label: '完成', status: 'published', grant: PLAN_PERMISSIONS.complete },
}
const editing = ref<ProductionPlan>()
const design = ref<PlanItem>()
const documentNo = ref('')
const busy = ref(false)
const keyword = ref('')
const state = ref<PlanStatus>()
const focused = ref(props.focus)
watch([keyword, state], () => { focused.value = undefined })
watch(() => props.focus, focus => { focused.value = focus })
const page = usePage<ProductionPlan>(async (cursor, pageNumber) => {
  if (focused.value) return { total: 1, data: [await queryPlan(props.kind, focused.value.planNo)] }
  return queryPlans(props.kind, keyword.value.trim(), state.value, cursor, pageNumber)
}, [keyword, state, focused, () => props.refreshVersion])
const { rows, loading } = page

function canScheduleItem(plan: ProductionPlan, item: PlanItem) {
  return boardSchedule.value && plan.status === 'published' && !item.frozen && auth.hasPermission(PLAN_PERMISSIONS.schedule)
}

function canToggleFreeze(plan: ProductionPlan, item: PlanItem) {
  return props.kind === 'production' && plan.status === 'published'
    && auth.hasPermission(item.frozen ? PLAN_PERMISSIONS.unfreeze : PLAN_PERMISSIONS.freeze)
}

function hasItemActions(plan: ProductionPlan) {
  return plan.items.some(item => canScheduleItem(plan, item) || canToggleFreeze(plan, item))
}

function productCodes(plan: ProductionPlan) {
  return [...new Set(plan.items.map(item => item.product_code))].join('、')
}

function total(plan: ProductionPlan, field: 'quantity' | 'completed_quantity') {
  return plan.items.reduce((sum, item) => sum + BigInt(item[field]), 0n).toLocaleString('zh-CN')
}

async function confirmPlanAction(plan: ProductionPlan, label: string, perform: () => Promise<unknown>) {
  if (busy.value || loading.value) return
  busy.value = true
  try {
    const accepted = await confirmAction({
      title: title.value, message: `确定对计划 ${plan.no} 执行“${label}”？`,
      type: label === actions.cancel.label ? 'danger' : 'warning',
      confirmText: label, submit: perform, successMessage: `计划 ${plan.no} ${label}成功`,
    })
    if (accepted) emit('changed')
  } finally {
    busy.value = false
  }
}

function change(plan: ProductionPlan, action: PlanAction) {
  void confirmPlanAction(plan, actions[action].label, () => commands.changeState(plan, action))
}

function freeze(plan: ProductionPlan, item: PlanItem) {
  const label = `${item.frozen ? '解冻' : '冻结'} ${item.product_code} · ${item.version}/${item.edition}`
  void confirmPlanAction(plan, label, () => commands.freeze(plan, item.id, !item.frozen))
}

</script>

<template>
  <DataTableCard v-model:search="keyword" :search-placeholder="kind === 'production' ? '计划号 / 厂编 / 客户单号' : '计划号 / 厂编'">
    <template #title>{{ title }}</template>
    <template #actions>
      <ElButton v-if="focused" @click="focused = undefined">返回列表</ElButton>
      <ElButton :loading="loading" @click="page.refresh">刷新</ElButton>
      <slot name="actions" />
    </template>
    <template #filters>
      <ElFormItem><ElSelect v-model="state" clearable placeholder="全部状态">
        <ElOption v-for="(label, value) in statusLabels" :key="value" :value="value" :label="label" />
      </ElSelect></ElFormItem>
    </template>
    <ResizableTable :width-key="kind === 'production' ? 'planning.production-plans' : 'planning.plans'" :data="rows" row-key="no" v-loading="loading"
      :expand-row-keys="focused ? [focused.planNo] : undefined">
      <ElTableColumn type="expand">
        <template #default="{ row: plan }">
          <p v-if="kind === 'production' && plan.note" class="plan-note">备注　{{ plan.note }}</p>
          <ElTable :data="plan.items" row-key="id" :current-row-key="focused?.planItemId" highlight-current-row>
            <ElTableColumn v-if="kind === 'production'" label="厂编 / 版本 / 版号" min-width="200">
              <template #default="{ row }">
                <ElButton link type="primary" title="查看产品设计" @click="design = row">
                  {{ row.product_code }} · {{ row.version }} / {{ row.edition }}
                </ElButton>
                <ElTag v-if="row.frozen" type="warning" size="small">冻结中</ElTag>
              </template>
            </ElTableColumn>
            <template v-else>
              <ElTableColumn prop="product_code" label="厂编" min-width="120" />
              <ElTableColumn prop="version" label="版本" />
              <ElTableColumn prop="edition" label="版号" />
              <ElTableColumn label="备料对象" min-width="190">
                <template #default="{ row }">{{ row.item_kind === 'finished' ? '成品' : row.part_code }}</template>
              </ElTableColumn>
            </template>
            <ElTableColumn prop="quantity" label="计划数" />
            <ElTableColumn prop="completed_quantity" label="合格实收" />
            <ElTableColumn v-if="kind === 'stocking' || hasItemActions(plan)" label="操作" min-width="155">
              <template #default="{ row }">
                <ElButton v-if="kind === 'stocking'" link type="primary" @click="design = row">设计</ElButton>
                <ElButton v-if="canScheduleItem(plan, row)"
                  link type="primary" @click="router.push({ name: 'department-work-orders', query: {
                    view: 'progress', kind, plan_no: plan.no, planItemId: String(row.id), schedule: String(Date.now()),
                  } })">排产</ElButton>
                <ElButton v-if="canToggleFreeze(plan, row)"
                  link type="warning" :disabled="busy || loading" @click="freeze(plan, row)">{{ row.frozen ? '解冻' : '冻结' }}</ElButton>
              </template>
            </ElTableColumn>
          </ElTable>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="no" label="计划号" min-width="160">
        <template #default="{ row }">
          <ElButton v-if="kind === 'production'" link type="primary" title="查看计划单据" @click="documentNo = row.no">{{ row.no }}</ElButton>
          <span v-else>{{ row.no }}</span>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="kind === 'production'" label="客户单号" min-width="140">
        <template #default="{ row }">
          <ElButton v-if="auth.hasPermission('order:view')" link type="primary" @click="emit('showOrder', row.order_no)">{{ row.order_no }}</ElButton>
          <span v-else>{{ row.order_no }}</span>
        </template>
      </ElTableColumn>
      <template v-if="kind === 'production'">
        <ElTableColumn label="厂编" min-width="140">
          <template #default="{ row }">{{ productCodes(row) }}</template>
        </ElTableColumn>
        <ElTableColumn label="合格入库 / 计划数" min-width="150">
          <template #default="{ row }">
            <span class="plan-counts">{{ total(row, 'completed_quantity') }} / {{ total(row, 'quantity') }}</span>
          </template>
        </ElTableColumn>
      </template>
      <ElTableColumn label="状态" width="100"><template #default="{ row }">{{ statusLabels[(row as ProductionPlan).status] }}</template></ElTableColumn>
      <ElTableColumn v-if="kind === 'stocking'" label="创建时间" width="170"><template #default="{ row }">{{ formatBusinessDateTime(row.created_at) }}</template></ElTableColumn>
      <ElTableColumn v-if="kind === 'stocking'" prop="note" label="备注" min-width="140" />
      <ElTableColumn label="操作" min-width="220">
        <template #default="{ row }">
          <ElButton v-if="kind === 'stocking'" link type="primary" @click="documentNo = row.no">单据</ElButton>
          <ElButton v-if="row.status === 'draft' && (kind === 'production'
            ? row.order_status === 'published' && auth.hasPermission(PLAN_PERMISSIONS.edit) && auth.hasPermission('order:view')
            : auth.hasPermission(PLAN_PERMISSIONS.preparationEdit))"
            link type="primary" :disabled="busy || loading" @click="editing = row">编辑</ElButton>
          <ElButton v-if="!boardSchedule && row.status === 'published' && auth.hasPermission(PLAN_PERMISSIONS.schedule)" link type="primary"
            @click="router.push({ name: 'department-work-orders', query: { view: 'schedule', kind, plan_no: row.no } })">排产</ElButton>
          <template v-for="(action, key) in actions" :key="key">
            <ElButton v-if="row.status === action.status && auth.hasPermission(action.grant)
              && (key !== 'publish' || kind === 'stocking' || row.order_status === 'published')"
              :disabled="busy || loading" link :type="key === 'cancel' ? 'danger' : 'primary'" @click="change(row, key)">{{ action.label }}</ElButton>
          </template>
        </template>
      </ElTableColumn>
    </ResizableTable>
    <PageControls :page="page" />
  </DataTableCard>
  <PlanEditor v-if="editing" :plan="editing" @close="editing = undefined" @saved="editing = undefined; emit('changed')" />
  <DetailDialog :model-value="!!documentNo" :title="title + '单据'" @closed="documentNo = ''" size="lg">
    <ProductionDocumentPrintDialog v-if="documentNo" :kind="kind === 'production' ? 'production_plan' : 'stocking_plan'" :number="documentNo" />
  </DetailDialog>
  <DetailDialog :model-value="!!design" title="计划产品设计" @closed="design = undefined" size="xl">
    <PlanProductDesign v-if="design" :item="design" />
  </DetailDialog>
</template>

<style scoped>
.plan-note { margin: 0; padding: 10px 16px; color: var(--erp-text-secondary); text-align: left; overflow-wrap: anywhere; }
.plan-counts { font-variant-numeric: tabular-nums; }
</style>
