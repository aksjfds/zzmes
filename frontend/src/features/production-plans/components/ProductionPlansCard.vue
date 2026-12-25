<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { useSearchTerm } from '@/shared/table/useSearchTerm'
import PlanActionButton from './PlanActionButton.vue'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import { DetailDialog, useConfirm } from '@/shared/dialog'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { PLAN_PERMISSIONS, PREPARATION_ACTIONS } from '@/permission/constants'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { useCompactViewport } from '@/shared/layout/useCompactViewport'
import { usePage } from '../api/usePage'
import PageControls from './PageControls.vue'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { queryPlans, queryPlan, usePlanCommands } from '../api/plans'
import type { PlanAction, PlanItem, PlanKind, PlanStatus, ProductionPlan } from '../domain/types'
import ProductionDocumentPrintDialog from './ProductionDocumentPrintDialog.vue'
import PlanEditor from './PlanEditor.vue'
import SupplementPlanEditor from './SupplementPlanEditor.vue'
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
const compact = useCompactViewport()
const boardSchedule = computed(() => props.kind === 'production' && auth.hasPermission('plan:progress'))
const commands = usePlanCommands()
const title = computed(() => props.kind === 'stocking' ? '备料计划' : '生产计划')
const statusLabels = { draft: '草稿', published: '已发布', cancelled: '已取消', completed: '已完成' }
const statePermissions = props.kind === 'stocking' ? PREPARATION_ACTIONS : PLAN_PERMISSIONS
const actions: Record<PlanAction, { label: string; status: PlanStatus; grant: string }> = {
  publish: { label: '发布', status: 'draft', grant: statePermissions.confirm },
  cancel: { label: '取消计划', status: 'draft', grant: statePermissions.cancel },
  withdraw: { label: '撤回发布', status: 'published', grant: statePermissions.unconfirm },
  complete: { label: '完成', status: 'published', grant: statePermissions.complete },
}
const editing = ref<ProductionPlan>()
const supplement = ref<{ source?: ProductionPlan; draft?: ProductionPlan }>()
function editPlan(plan: ProductionPlan) {
  if (plan.source_plan_no) {
    supplement.value = { source: rows.value.find(row => row.no === plan.source_plan_no), draft: plan }
  } else editing.value = plan
}
const design = ref<PlanItem>()
const documentNo = ref('')
const busy = ref(false)
const keyword = ref('')
const term = useSearchTerm(keyword)
const state = ref<PlanStatus>()
const focused = ref(props.focus)
watch([term, state], () => { focused.value = undefined })
watch(() => props.focus, focus => { focused.value = focus })
const page = usePage<ProductionPlan>(async (cursor, pageNumber) => {
  if (focused.value) return { total: 1, data: [await queryPlan(props.kind, focused.value.planNo)] }
  return queryPlans(props.kind, term.value, state.value, cursor, pageNumber)
}, [term, state, focused, () => props.refreshVersion])
const { rows, loading } = page

function showSchedule(plan: ProductionPlan) {
  return boardSchedule.value && plan.status === 'published' && auth.hasPermission(PLAN_PERMISSIONS.schedule)
}

function canToggleFreeze(plan: ProductionPlan, item: PlanItem) {
  return props.kind === 'production' && plan.status === 'published'
    && auth.hasPermission(item.frozen ? PLAN_PERMISSIONS.unfreeze : PLAN_PERMISSIONS.freeze)
}

function hasItemActions(plan: ProductionPlan) {
  return showSchedule(plan) || plan.items.some(item => canToggleFreeze(plan, item))
}

async function confirmPlanAction(plan: ProductionPlan, label: string, perform: () => Promise<unknown>, hint = '') {
  if (busy.value || loading.value) return
  busy.value = true
  try {
    const accepted = await confirmAction({
      title: title.value, message: `确定对计划 ${plan.no} 执行“${label}”？`, description: hint,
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
  const label = `${item.frozen ? '解冻' : '冻结'} ${formatFactoryCode(item)}`
  const hint = item.frozen ? '' : '暂停排产、配置工艺、投料、出料、新派工、主流程首次送检、领料开单、移料和外购入库。已有派工和交接单、质检、返修及复检可继续办理。'
  void confirmPlanAction(plan, label, () => commands.freeze(plan, item.id, !item.frozen), hint)
}

</script>

<template>
  <DataTableCard v-model:search="keyword" :search-placeholder="kind === 'production' ? '计划号 / 厂编 / 客户单号' : '计划号 / 厂编'">
    <template #title>{{ title }}</template>
    <template #actions>
      <ElButton v-if="focused" @click="focused = undefined">返回列表</ElButton>
      <RefreshButton :loading="loading" @refresh="page.refresh" />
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
          <ElTable class="plan-lines" :data="plan.items" row-key="id"
            :current-row-key="focused?.planItemId" highlight-current-row>
            <ElTableColumn v-if="kind === 'production'" type="index" label="序号" width="60" align="center" />
            <ElTableColumn label="厂编" min-width="160">
              <template #default="{ row }">
                <ElButton link type="primary" title="查看产品设计" @click="design = row">
                  {{ formatFactoryCode(row) }}
                </ElButton>
                <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag>
              </template>
            </ElTableColumn>
            <ElTableColumn prop="product_name" label="品名" min-width="160" />
            <ElTableColumn v-if="kind === 'stocking'" label="物料" min-width="190">
              <template #default="{ row }">
                <span v-if="row.item_kind === 'finished'">{{ row.product_code }} · 成品</span>
                <span v-else>{{ row.part_code }} · {{ row.part_name }}</span>
              </template>
            </ElTableColumn>
            <ElTableColumn label="已入库 / 计划数" min-width="165" align="right">
              <template #default="{ row }"><QuantityPair :actual="row.completed_quantity" :total="row.quantity" /></template>
            </ElTableColumn>
            <ElTableColumn label="排产日期" min-width="220">
              <template #default="{ row }">
                <span v-if="!row.first_due_date" class="erp-muted">未排产</span>
                <span v-else-if="row.first_due_date === row.last_due_date">{{ row.first_due_date }}</span>
                <span v-else>{{ row.first_due_date }} 至 {{ row.last_due_date }}</span>
              </template>
            </ElTableColumn>
            <ElTableColumn v-if="hasItemActions(plan)" label="操作" min-width="155" class-name="table-actions" :show-overflow-tooltip="false">
              <template #default="{ row }">
                <PlanActionButton v-if="showSchedule(plan)" :frozen="row.frozen"
                  link @click="router.push({ name: 'department-work-orders', query: {
                    view: 'progress', kind, plan_no: plan.no, planItemId: String(row.id), schedule: String(Date.now()),
                  } })">排产</PlanActionButton>
                <ElButton v-if="canToggleFreeze(plan, row)"
                  link type="warning" :disabled="busy || loading" @click="freeze(plan, row)">{{ row.frozen ? '解冻' : '冻结' }}</ElButton>
              </template>
            </ElTableColumn>
          </ElTable>
          <p v-if="kind === 'production' && plan.note" class="plan-note">备注　{{ plan.note }}</p>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="no" label="计划号" min-width="160">
        <template #default="{ row }">
          <ElButton link type="primary" title="查看计划单据" @click="documentNo = row.no">{{ row.no }}</ElButton>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="kind === 'production'" label="来源计划" min-width="150">
        <template #default="{ row }">
          <ElButton v-if="row.source_plan_no" link type="primary" @click="documentNo = row.source_plan_no">{{ row.source_plan_no }}</ElButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="kind === 'production'" label="客户单号" min-width="140">
        <template #default="{ row }">
          <ElButton v-if="auth.hasPermission('order:view')" link type="primary" @click="emit('showOrder', row.order_no)">{{ row.order_no }}</ElButton>
          <span v-else>{{ row.order_no }}</span>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="created_at" label="创建日期" width="120">
        <template #default="{ row }">{{ formatBusinessDateTime(row.created_at).slice(0, 10) }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="kind === 'production'" prop="delivery_date" label="交货日期" width="120" />
      <ElTableColumn label="状态" width="100">
        <template #default="{ row }">
          <ElTag size="small" :type="row.status === 'completed' ? 'success' : row.status === 'published' ? 'primary' : row.status === 'draft' ? 'warning' : 'info'">
            {{ statusLabels[(row as ProductionPlan).status] }}
          </ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="kind === 'stocking'" prop="note" label="备注" min-width="140" />
      <ElTableColumn label="操作" :width="kind === 'production' ? 240 : 210" :fixed="compact ? false : 'right'" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <ElButton v-if="kind === 'production' && !row.source_plan_no && row.order_status === 'published'
            && (row.status === 'published' || row.status === 'completed') && auth.hasPermission(PLAN_PERMISSIONS.add)"
            link type="primary" :disabled="busy || loading" @click="supplement = { source: row }">补料</ElButton>
          <ElButton v-if="row.status === 'draft' && (kind === 'production'
            ? row.order_status === 'published' && auth.hasPermission(PLAN_PERMISSIONS.edit) && (row.source_plan_no || auth.hasPermission('order:view'))
            : auth.hasPermission(PLAN_PERMISSIONS.preparationEdit))"
            link type="primary" :disabled="busy || loading" @click="editPlan(row)">编辑</ElButton>
          <PlanActionButton v-if="!boardSchedule && auth.hasPermission('plan:tasks') && row.status === 'published' && auth.hasPermission(PLAN_PERMISSIONS.schedule)"
            link :frozen="row.items.every((item: PlanItem) => item.frozen)"
            @click="router.push({ name: 'department-work-orders', query: { view: 'schedule', kind, plan_no: row.no } })">排产</PlanActionButton>
          <template v-for="(action, key) in actions" :key="key">
            <ElButton v-if="row.status === action.status && auth.hasPermission(action.grant)
              && (key !== 'withdraw' || !row.has_supplements)
              && (key !== 'publish' || kind === 'stocking' || row.order_status === 'published')"
              :disabled="busy || loading" link :type="key === 'cancel' ? 'danger' : 'primary'" @click="change(row, key)">{{ action.label }}</ElButton>
          </template>
        </template>
      </ElTableColumn>
    </ResizableTable>
    <PageControls :page="page" />
  </DataTableCard>
  <PlanEditor v-if="editing" :plan="editing" @close="editing = undefined" @saved="editing = undefined; emit('changed')" />
  <SupplementPlanEditor v-if="supplement" v-bind="supplement" @close="supplement = undefined"
    @saved="supplement = undefined; emit('changed')" />
  <ProductionDocumentPrintDialog v-if="documentNo" :title="title + '单据'" @closed="documentNo = ''"
    :kind="kind === 'production' ? 'production_plan' : 'stocking_plan'" :number="documentNo" />
  <DetailDialog :model-value="!!design" title="计划产品设计" @closed="design = undefined" size="xl">
    <PlanProductDesign v-if="design" :item="design" />
  </DetailDialog>
</template>

<style scoped>
.plan-lines { margin: 12px auto; width: calc(100% - 32px); }
.plan-note { margin: 0; padding: 10px 16px; color: var(--erp-text-secondary); text-align: left; overflow-wrap: anywhere; }
</style>
