<script setup lang="ts">
import DepartmentReportPanel from './DepartmentReportPanel.vue'
defineProps<{ initialPlanNo?: string; inDialog?: boolean }>()
</script>

<template>
  <DepartmentReportPanel department-code="pmc" :initial-plan-no="initialPlanNo" :in-dialog="inDialog" />
</template>
