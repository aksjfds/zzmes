<script setup lang="ts">
import { provideTabQueries } from '../api/tabQueries'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { PMC_MATERIAL_PERMISSIONS, DISPATCH_ACTIONS, HANDOFF_LIST_PERMISSIONS, HANDOFF_READ_PERMISSIONS, QC_HANDOFF_ACTIONS } from '@/permission/constants'
import { departmentNames as names } from '@/features/production-departments'
import PageHeader from '@/shared/layout/PageHeader.vue'
import TasksPanel from '../execution/TasksPanel.vue'
import QualityPanel from '../execution/QualityPanel.vue'
import DispatchPanel from '../execution/DispatchPanel.vue'
import PlanProgressBoard from './PlanProgressBoard.vue'
import ProductionBoard from './ProductionBoard.vue'
import MaterialRequestsPanel from './MaterialRequestsPanel.vue'
import MaterialDocumentsPanel from './MaterialDocumentsPanel.vue'
import QualityMaterialsCard from './QualityMaterialsCard.vue'
import DepartmentMaterialsPanel from './DepartmentMaterialsPanel.vue'
import DepartmentLedgerPanel from './DepartmentLedgerPanel.vue'
import ProductionReportDialog from './ProductionReportDialog.vue'

const props = defineProps<{ code: string }>()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const tab = ref('')
provideTabQueries(tab)
const includeSales = computed(() => props.code === 'warehouse' && auth.hasPermission('sales:records'))
const canViewQuality = computed(() => props.code === 'qc'
  && auth.hasPermission(['qc:history', 'qc:assign', 'qc:inspect', 'qc:reinspect', 'return:create']))
const canReadQcTransfers = computed(() => Boolean(props.code) && auth.user?.role === 'production'
  && auth.hasPermission([...HANDOFF_READ_PERMISSIONS, ...QC_HANDOFF_ACTIONS]))
const tabs = computed(() => [
  { name: 'progress', label: '生产计划', show: !props.code && auth.hasPermission('plan:progress') },
  { name: 'stocking', label: '备料计划', show: !props.code && auth.hasPermission('preparation:progress') },
  { name: 'orders', label: '客户订单', show: !props.code && auth.hasPermission('order:progress') },
  { name: 'schedule', label: props.code ? '工序任务' : '任务与排产',
    show: props.code ? props.code !== 'warehouse' && auth.hasPermission('department:work-order:view')
      : auth.hasPermission('plan:tasks') },
  { name: 'dispatch', label: '派工', show: canViewQuality.value || Boolean(props.code) && !['qc', 'warehouse'].includes(props.code)
    && auth.user?.role === 'production'
    && (auth.hasPermission('grinding:assign')
      || (auth.hasPermission('material:view') && auth.hasPermission(DISPATCH_ACTIONS))) },
  { name: 'materials', label: props.code === 'warehouse' ? (auth.hasPermission('stock:view') ? '库存' : '入库') : '物料',
    show: props.code === 'qc' ? auth.hasPermission(['material:view', 'qc:good-in', 'qc:scrap-issue'])
      : auth.user?.role === 'planner' ? auth.hasPermission(PMC_MATERIAL_PERMISSIONS)
        : props.code === 'warehouse' ? auth.hasPermission(['stock:view', 'warehouse:manual-stock', 'warehouse:purchase-receive'])
          : auth.hasPermission(['material:view', 'material:document']) },
  { name: 'requests', label: props.code === 'warehouse' ? '领料处理' : '领料申请',
    show: props.code !== 'qc'
      && auth.hasPermission(['material-request:view', 'material-request:ticket', 'material-request:create']) },
  { name: 'handoffs', label: '物料交接', show: includeSales.value || canReadQcTransfers.value
    || auth.hasPermission(HANDOFF_LIST_PERMISSIONS) },
  { name: 'ledger', label: '操作流水', show: auth.hasPermission('ledger:view') },
  { name: 'reports', label: '计划报表', show: auth.hasPermission(['plan:report-view', 'plan:report-export']) },
].filter(item => item.show))
watch([tabs, () => route.query.view, () => route.query.kind], () => {
  const view = route.query.view === 'progress' && route.query.kind === 'stocking' ? 'stocking' : route.query.view
  tab.value = tabs.value.find(item => item.name === view)?.name ?? tabs.value[0]?.name ?? ''
}, { immediate: true })
function change(name: string | number) {
  if (name === route.query.view && !(name === 'progress' && route.query.kind === 'stocking')) return
  void router.replace({ query: { ...route.query, view: String(name), kind: undefined, plan_no: undefined,
    planItemId: undefined, order_no: undefined, schedule: undefined } })
}
</script>
<template>
  <main class="workspace">
    <PageHeader :section-name="code ? names[code] ?? code : '生产协同'" :page-title="code ? '工作台' : '生产进度'" />
    <ElTabs v-if="tabs.length" :key="code" v-model="tab" class="workspace-tabs" @tab-change="change">
      <ElTabPane v-for="item in tabs" :key="item.name" :name="item.name" :label="item.label" lazy>
        <PlanProgressBoard v-if="item.name === 'progress'" />
        <TasksPanel v-else-if="item.name === 'schedule'" :department-code="code" />
        <QualityPanel v-else-if="item.name === 'dispatch' && canViewQuality" />
        <DispatchPanel v-else-if="item.name === 'dispatch'" />
        <ProductionBoard v-else-if="item.name === 'stocking' || item.name === 'orders'" :view="item.name" />
        <QualityMaterialsCard v-else-if="item.name === 'materials' && code === 'qc'" />
        <DepartmentMaterialsPanel v-else-if="item.name === 'materials'" :department-code="code" />
        <MaterialRequestsPanel v-else-if="item.name === 'requests'" :processing="code === 'warehouse'" />
        <MaterialDocumentsPanel v-else-if="item.name === 'handoffs'" :include-qc="canReadQcTransfers" :include-sales="includeSales" />
        <DepartmentLedgerPanel v-else-if="item.name === 'ledger'" />
        <ProductionReportDialog v-else-if="item.name === 'reports'" />
      </ElTabPane>
    </ElTabs>
    <ElEmpty v-else description="暂无工作台权限" />
  </main>
</template>
<style scoped>
.workspace { min-width: 0; max-width: 100%; padding: 32px; box-sizing: border-box; }
@media (max-width: 760px) { .workspace { padding: 24px 16px; } }
</style>
