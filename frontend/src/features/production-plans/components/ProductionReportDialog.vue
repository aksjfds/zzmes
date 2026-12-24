<script setup lang="ts">
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { computed, ref } from 'vue'
import { departmentNames } from '@/features/production-departments'
import { useAuthStore } from '@/stores/auth'
import { PLAN_PERMISSIONS } from '@/permission/constants'
import { type ProductionScope, type ReportPlan, type ReportRequest } from '../api/reports'
import ReportPlans from './ReportPlans.vue'
import ReportPreview from './ReportPreview.vue'
import DepartmentReportPanel from './DepartmentReportPanel.vue'

defineProps<{ initialPlanNo?: string; inDialog?: boolean }>()
const auth = useAuthStore()
const type = ref<'summary' | 'department' | 'facts'>('summary')
const department = ref('')
const plans = ref<ReportPlan[]>([])
const product = ref('')
const dates = ref<[string, string] | null>(null)
const scope = computed<ProductionScope | undefined>(() => {
  if (type.value === 'facts' || (type.value === 'department' && !department.value)) return
  return {
    report_type: type.value, department_code: type.value === 'department' ? department.value : undefined,
    delivery_from: dates.value?.[0], delivery_to: dates.value?.[1], product: product.value,
  }
})
const request = computed<ReportRequest | undefined>(() => scope.value
  ? { filters: { ...scope.value, plans: plans.value } } : undefined)
</script>
<template>
  <template v-if="auth.user?.role === 'planner' && auth.hasPermission([PLAN_PERMISSIONS.reportView, PLAN_PERMISSIONS.report])">
    <SearchFilters :class="{ 'report-fields': inDialog }" aria-label="报表类型与部门">
      <ElSelect v-model="type" aria-label="报表类型">
        <ElOption value="summary" label="生产进度总表" />
        <ElOption value="department" label="部门进度" />
        <ElOption value="facts" label="部门业务报表" />
      </ElSelect>
      <ElSelect v-if="type !== 'summary'" v-model="department" placeholder="选择部门">
        <ElOption v-for="(name, code) in departmentNames" :key="code" :label="name" :value="code" />
      </ElSelect>
      <ElInput v-if="inDialog && scope" v-model.trim="product" placeholder="厂编或物料" maxlength="200" clearable />
    </SearchFilters>
    <ReportPreview :in-dialog="inDialog" v-if="scope && request" :request="request" :title="type === 'summary' ? '生产进度总表' : departmentNames[department] + '生产进度'"
      :can-preview="auth.hasPermission(PLAN_PERMISSIONS.reportView)" :can-export="auth.hasPermission(PLAN_PERMISSIONS.report)">
      <SearchFilters v-if="!inDialog" aria-label="生产报表筛选">
        <ElInput v-model.trim="product" placeholder="厂编或物料" maxlength="200" clearable />
        <ElDatePicker v-model="dates" type="daterange" value-format="YYYY-MM-DD" range-separator="至"
          start-placeholder="订单交期开始" end-placeholder="订单交期结束" />
      </SearchFilters>
      <ReportPlans :initial-plan-no="initialPlanNo" v-model="plans" :scope="scope">
        <template v-if="inDialog" #filters>
          <ElDatePicker v-model="dates" type="daterange" value-format="YYYY-MM-DD" range-separator="至"
            start-placeholder="订单交期开始" end-placeholder="订单交期结束" />
        </template>
      </ReportPlans>
    </ReportPreview>
    <DepartmentReportPanel :in-dialog="inDialog" v-else-if="type === 'facts' && department" :key="department" :department-code="department" />
  </template>
  <ElEmpty v-else description="需 PMC 计划报表权限" />
</template>

<style scoped>
.report-fields { flex-wrap: nowrap; }
.report-fields :deep(> .el-select),
.report-fields :deep(> .el-input) { flex: 1 1 0; }
</style>
