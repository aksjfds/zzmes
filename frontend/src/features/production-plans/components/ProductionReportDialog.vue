<script setup lang="ts">
import { computed, ref } from 'vue'
import { departmentNames } from '@/features/production-departments'
import { useAuthStore } from '@/stores/auth'
import { PLAN_PERMISSIONS } from '@/permission/constants'
import { type ProductionScope, type ReportPlan, type ReportRequest } from '../api/reports'
import ReportPlans from './ReportPlans.vue'
import ReportPreview from './ReportPreview.vue'
import DepartmentReportPanel from './DepartmentReportPanel.vue'

defineProps<{ initialPlanNo?: string }>()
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
  <template v-if="auth.user?.role === 'planner' && auth.hasPermission(PLAN_PERMISSIONS.report)">
    <div class="fields">
      <ElRadioGroup v-model="type">
        <ElRadioButton value="summary">生产进度总表</ElRadioButton>
        <ElRadioButton value="department">部门进度</ElRadioButton>
        <ElRadioButton value="facts">部门业务报表</ElRadioButton>
      </ElRadioGroup>
      <ElSelect v-if="type !== 'summary'" v-model="department" placeholder="选择部门">
        <ElOption v-for="(name, code) in departmentNames" :key="code" :label="name" :value="code" />
      </ElSelect>
    </div>
    <ReportPreview v-if="scope && request" :request="request" :title="type === 'summary' ? '生产进度总表' : departmentNames[department] + '生产进度'" can-preview can-export>
      <div class="fields">
        <ElInput v-model.trim="product" placeholder="厂编或物料" maxlength="200" clearable />
        <ElDatePicker v-model="dates" type="daterange" value-format="YYYY-MM-DD" range-separator="至"
          start-placeholder="订单交期开始" end-placeholder="订单交期结束" />
      </div>
      <ReportPlans :initial-plan-no="initialPlanNo" v-model="plans" :scope="scope" />
    </ReportPreview>
    <DepartmentReportPanel v-else-if="type === 'facts' && department" :key="department" :department-code="department" />
  </template>
  <ElEmpty v-else description="需 PMC 计划报表权限" />
</template>
<style scoped>
.fields { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 16px; }
.el-input, .el-select { width: min(100%, 235px); }
</style>
