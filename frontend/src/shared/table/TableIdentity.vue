<script setup lang="ts">
defineProps<{ primary: string; secondary?: string | null }>()
</script>

<template>
  <span class="identity">
    <strong :title="primary">{{ primary || '—' }}</strong>
    <span v-if="secondary && secondary !== primary" class="erp-muted" :title="secondary">{{ secondary }}</span>
  </span>
</template>

<style scoped>
.identity { display: grid; grid-template-columns: minmax(0, 1fr); line-height: 1.5; text-align: inherit; }
.identity > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.identity strong { font-weight: 600; color: var(--erp-text); }
.identity .erp-muted { font-size: 13px; }
</style>
