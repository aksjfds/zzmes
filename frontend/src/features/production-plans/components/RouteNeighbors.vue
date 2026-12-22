<script setup lang="ts">
import { operationName } from '@/features/process-designer'

defineProps<{ upstream: string[]; downstream: string[] }>()
</script>

<template>
  <span class="neighbors">
    <span>{{ upstream.map(operationName).join('、') || '—' }}</span>
    <span class="erp-muted"> / </span>
    <span>{{ downstream.map(operationName).join('、') || '—' }}</span>
  </span>
</template>

<style scoped>
.neighbors { white-space: normal; overflow-wrap: anywhere; }
</style>
