<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { useSearchTerm } from '@/shared/table/useSearchTerm'
import { useAuthStore } from '@/app/stores/auth'
import { operationName } from '@/features/engineering'
import { departmentNames } from '@/features/organization'
import { operations, payReports, productionReports, reportPermission, reportTypes, titles, type DepartmentReportType } from './department-reports'
import type { ReportPlan, ReportRequest } from './reports'
import ReportPreview from './ReportPreview.vue'
import ReportPlans from './ReportPlans.vue'

const props = defineProps<{ departmentCode: string; inDialog?: boolean; initialPlanNo?: string }>()
const auth = useAuthStore()
const planner = computed(() => props.departmentCode === 'pmc' && auth.user?.role === 'planner')
const owner = ref(props.departmentCode)
function can(type: DepartmentReportType, action: 'view' | 'export') {
  if (planner.value) return !payReports.has(type) && auth.hasPermission('plan:report-' + action)
  const own = auth.user?.role === 'business' ? 'business' : auth.user?.department_code
  return own === owner.value && auth.hasPermission(reportPermission(type, action))
}
const types = computed(() => (reportTypes[owner.value] ?? []).filter(t => can(t, 'view') || can(t, 'export')))
const choice = ref<DepartmentReportType>(props.initialPlanNo ? 'production' : types.value[0]!)
const selected = computed(() => types.value.find(t => t === choice.value) ?? types.value[0])
const dates = ref<[string, string] | null>(null)
const department = ref('')
const node = ref('')
const plans = ref<ReportPlan[]>([])
const search = ref(props.initialPlanNo ?? '')
const term = useSearchTerm(search)
const scope = computed(() => selected.value === 'department' ? department.value : owner.value)
const nodes = computed(() => {
  const codes = scope.value ? operations[scope.value] ?? [] : Object.values(operations).flat()
  const allowed = auth.user?.operation_node_codes
  return planner.value || !allowed ? codes : codes.filter(code => allowed.includes(code))
})
const showNodes = computed(() => !!selected.value && !['components', 'issues'].includes(selected.value)
  && owner.value !== 'warehouse' && nodes.value.length > 1)
const withPlans = computed(() => !!selected.value && !['orders_progress', 'orders'].includes(selected.value)
  && !['warehouse', 'business'].includes(owner.value))
const planScope = computed(() => owner.value === 'pmc' ? {
  report_type: 'summary' as const, product: '',
} : undefined)
watch(owner, () => { choice.value = types.value[0]! })
watch([owner, selected], () => {
  search.value = ''
  dates.value = null
  plans.value = []
  department.value = ''
  node.value = ''
})
watch(department, () => { node.value = '' })
const request = computed<ReportRequest | undefined>(() => selected.value ? {
  department: owner.value,
  filters: {
    report_type: selected.value, plans: plans.value, product: '', keyword: term.value,
    date_from: dates.value?.[0], date_to: dates.value?.[1],
    department_code: department.value || undefined, operation_node_code: node.value || undefined,
  },
} : undefined)
</script>

<template>
  <ReportPreview v-if="selected && request" :in-dialog="inDialog" :request="request" :title="titles[selected]"
    :can-preview="can(selected, 'view')" :can-export="can(selected, 'export')" :pending="search.trim() !== term">
    <SearchFilters v-model:search="search" placeholder="搜索当前报表" :maxlength="200">
      <ElSelect v-if="planner" v-model="owner" aria-label="报表部门">
        <ElOption value="pmc" label="PMC" />
        <ElOption v-for="code in productionReports" :key="code" :value="code" :label="departmentNames[code]" />
      </ElSelect>
      <ElSelect :model-value="selected" aria-label="报表类型" @change="choice = $event">
        <ElOption v-for="type in types" :key="type" :value="type" :label="titles[type]" />
      </ElSelect>
      <ElSelect v-if="selected === 'department'" v-model="department" clearable placeholder="全部部门" aria-label="生产部门">
        <ElOption v-for="(name, code) in departmentNames" :key="code" :label="name" :value="code" />
      </ElSelect>
      <ElSelect v-if="showNodes" v-model="node" clearable placeholder="全部工序" aria-label="工序">
        <ElOption v-for="code in nodes" :key="code" :value="code" :label="operationName(code)" />
      </ElSelect>
      <ElDatePicker v-model="dates" type="daterange" value-format="YYYY-MM-DD" range-separator="至"
        start-placeholder="开始日期" end-placeholder="结束日期" />
    </SearchFilters>
    <details v-if="withPlans" :key="owner + ':' + selected" class="plan-filter">
      <summary>计划筛选{{ plans.length ? '（' + plans.length + '）' : '' }}</summary>
      <ReportPlans v-model="plans" :scope="planScope" />
    </details>
  </ReportPreview>
  <ElEmpty v-else description="暂无报表权限" />
</template>

<style scoped>
.plan-filter { margin-bottom: 16px; }
summary { width: fit-content; cursor: pointer; color: var(--erp-primary); font-size: 14px; }
.plan-filter[open] summary { margin-bottom: 12px; }
</style>
