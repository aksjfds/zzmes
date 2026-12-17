<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { departmentReports, departmentReportTypes, type DepartmentReportType } from '../api/department-reports'
import type { ReportPlan, ReportRequest } from '../api/reports'
import ReportPreview from './ReportPreview.vue'
import ReportPlans from './ReportPlans.vue'

const props = defineProps<{ departmentCode: string }>()
const auth = useAuthStore()
function can(type: DepartmentReportType, action: 'view' | 'export') {
  if (auth.user?.role === 'planner') return auth.hasPermission('plan:report-export')
  return auth.user?.role === 'production'
    && auth.user.department_code === props.departmentCode
    && auth.hasPermission(departmentReports[type].permission + ':' + action)
}
const types = computed(() => departmentReportTypes(props.departmentCode).filter(type => can(type, 'view') || can(type, 'export')))
const choice = ref<DepartmentReportType>()
const selected = computed(() => types.value.find(type => type === choice.value) ?? types.value[0])
const dates = ref<[string, string] | null>(null)
const product = ref('')
const worker = ref('')
const process = ref('')
const plans = ref<ReportPlan[]>([])
const request = computed<ReportRequest | undefined>(() => {
  if (!selected.value) return
  return {
    department: props.departmentCode,
    filters: {
      report_type: selected.value, plans: plans.value, product: product.value,
      date_from: dates.value?.[0], date_to: dates.value?.[1],
      ...(selected.value === 'issues' ? {} : { worker: worker.value, process: process.value }),
    },
  }
})
</script>
<template>
  <ReportPreview v-if="selected && request" :request="request" :title="departmentReports[selected].title"
    :can-preview="can(selected, 'view')" :can-export="can(selected, 'export')">
    <ElRadioGroup :model-value="selected" @change="choice = $event as DepartmentReportType">
      <ElRadioButton v-for="type in types" :key="type" :value="type">{{ departmentReports[type].title }}</ElRadioButton>
    </ElRadioGroup>
    <div class="fields">
      <ElDatePicker v-model="dates" type="daterange" value-format="YYYY-MM-DD" range-separator="至" start-placeholder="业务开始日期" end-placeholder="业务结束日期" />
      <ElInput v-model.trim="product" placeholder="厂编或物料" maxlength="200" clearable />
      <template v-if="selected !== 'issues'">
        <ElInput v-model.trim="worker" placeholder="工人编号或姓名" maxlength="200" clearable />
        <ElInput v-model.trim="process" placeholder="工艺编号或名称" maxlength="200" clearable />
      </template>
    </div>
    <ReportPlans v-model="plans" />
  </ReportPreview>
  <ElEmpty v-else description="暂无报表权限" />
</template>
<style scoped>
.fields { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-top: 16px; }
.el-input { width: min(100%, 220px); }
</style>
