<script setup lang="ts">
defineProps<{ names: string[] }>()
</script>

<template>
  <span v-if="names.length" class="table-tags">
    <ElTag v-for="(name, index) in names" :key="index" type="success" size="small">{{ name }}</ElTag>
  </span>
  <span v-else class="erp-muted">—</span>
</template>
