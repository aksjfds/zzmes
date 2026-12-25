<script setup lang="ts">
defineOptions({ inheritAttrs: false })
defineProps<{ frozen?: boolean; disabled?: boolean }>()
</script>

<template>
  <ElTooltip :disabled="!frozen" content="计划明细已冻结" placement="top">
    <span class="plan-action" :tabindex="frozen ? 0 : undefined">
      <ElButton v-bind="$attrs" type="primary" :disabled="frozen || disabled"><slot /></ElButton>
    </span>
  </ElTooltip>
</template>

<style scoped>
.plan-action { display: inline-flex; vertical-align: middle; }
.plan-action + .plan-action, .plan-action + .el-button { margin-left: 12px; }
.plan-action[tabindex] .el-button { pointer-events: none; }
</style>
