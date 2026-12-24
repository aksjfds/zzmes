<script setup lang="ts">
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { computed, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { departmentReports, departmentReportTypes, type DepartmentReportType } from '../api/department-reports'
import type { ReportPlan, ReportRequest } from '../api/reports'
import ReportPreview from './ReportPreview.vue'
import ReportPlans from './ReportPlans.vue'

const props = defineProps<{ departmentCode: string; inDialog?: boolean }>()
const auth = useAuthStore()
function can(type: DepartmentReportType, action: 'view' | 'export') {
  if (auth.user?.role === 'planner') return auth.hasPermission('plan:report-' + action)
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
  <ReportPreview :in-dialog="inDialog" v-if="selected && request" :request="request" :title="departmentReports[selected].title"
    :can-preview="can(selected, 'view')" :can-export="can(selected, 'export')">
    <SearchFilters class="department-filters" :class="{ 'with-worker': selected !== 'issues' }" aria-label="部门报表筛选">
      <ElSelect :model-value="selected" aria-label="部门报表类型" @change="choice = $event">
        <ElOption v-for="type in types" :key="type" :value="type" :label="departmentReports[type].title" />
      </ElSelect>
      <div class="filter-row">
        <ElDatePicker v-model="dates" type="daterange" value-format="YYYY-MM-DD" range-separator="至" start-placeholder="业务开始日期" end-placeholder="业务结束日期" />
        <ElInput v-model.trim="product" placeholder="厂编或物料" maxlength="200" clearable />
        <template v-if="selected !== 'issues'">
          <ElInput v-model.trim="worker" placeholder="工人编号或姓名" maxlength="200" clearable />
          <ElInput v-model.trim="process" placeholder="工艺编号或名称" maxlength="200" clearable />
        </template>
      </div>
    </SearchFilters>
    <ReportPlans v-model="plans" />
  </ReportPreview>
  <ElEmpty v-else description="暂无报表权限" />
</template>

<style scoped>
.dialog-content .department-filters {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.dialog-content .department-filters .filter-row { display: contents; }
.dialog-content .department-filters :deep(.el-date-editor) { width: 100%; }
.dialog-content .department-filters.with-worker {
  grid-template-columns: repeat(6, minmax(0, 1fr));
}
.dialog-content .department-filters.with-worker > .el-select,
.dialog-content .department-filters.with-worker .el-date-editor { grid-column: span 3; }
.dialog-content .department-filters.with-worker .filter-row > .el-input { grid-column: span 2; }
</style>
