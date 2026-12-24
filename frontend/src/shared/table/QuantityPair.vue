<script setup lang="ts">
defineProps<{ actual: number | bigint; total: number | bigint }>()
</script>

<template>
  <span class="quantities">
    <strong>{{ actual.toLocaleString('zh-CN') }}</strong>
    <span class="erp-muted"> / {{ total.toLocaleString('zh-CN') }}</span>
  </span>
</template>

<style scoped>
.quantities { overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.quantities strong { color: var(--erp-primary-strong); font-size: 16px; }
</style>
