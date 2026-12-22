<script setup lang="ts">
defineProps<{ items: Record<string, string | number | null | undefined> }>()
</script>

<template>
  <dl class="dialog-summary">
    <div v-for="(value, label) in items" :key="label">
      <dt>{{ label }}</dt>
      <dd>{{ value ?? '—' }}</dd>
    </div>
  </dl>
</template>

<style scoped>
.dialog-summary {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(145px, 100%), 1fr));
  gap: 12px 20px;
  padding: 16px;
  margin: 0 0 20px;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  background: var(--erp-surface-muted);
}
dt { font-size: 12px; color: var(--erp-text-secondary); }
dd { font-weight: 600; margin: 5px 0 0; overflow-wrap: anywhere; }
</style>
