<script setup lang="ts">
defineProps<{ names: string[] }>()
</script>

<template>
  <span v-if="names.length" class="process-tags">
    <ElTag v-for="(name, index) in names" :key="index" type="success" size="small">{{ name }}</ElTag>
  </span>
  <span v-else class="erp-muted">—</span>
</template>

<style scoped>
.process-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.process-tags .el-tag { max-width: 100%; height: auto; min-height: 20px; white-space: normal; overflow-wrap: anywhere; line-height: 18px; }
</style>
