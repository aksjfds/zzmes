<script setup lang="ts">
defineProps<{ numbers: string[]; readonly?: boolean }>()
defineEmits<{ select: [number: string] }>()
</script>

<template>
  <div class="references">
    <template v-for="no in numbers" :key="no">
      <span v-if="readonly">{{ no }}</span>
      <ElButton v-else link type="primary" @click="$emit('select', no)">{{ no }}</ElButton>
    </template>
  </div>
</template>

<style scoped>
.references { display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; color: var(--erp-primary); }
.references > * { margin: 0; height: auto; white-space: normal; overflow-wrap: anywhere; }
.references :deep(.el-button > span) { min-width: 0; white-space: normal; }
</style>
