<script setup lang="ts">
import { departmentNames } from '@/features/organization'
import PageHeader from '@/shared/layout/PageHeader.vue'
import DepartmentReportPanel from './DepartmentReportPanel.vue'

defineProps<{ departmentCode: string }>()
</script>
<template>
  <main class="department-reports">
    <PageHeader section-name="报表" :page-title="(departmentCode === 'business' ? '业务部' : departmentCode === 'pmc' ? 'PMC' : departmentNames[departmentCode]) + '报表'" />
    <DepartmentReportPanel :key="departmentCode" :department-code="departmentCode" />
  </main>
</template>
<style scoped>
.department-reports { min-width: 0; padding: clamp(16px, 3vw, 32px); display: grid; gap: 20px; }
</style>
