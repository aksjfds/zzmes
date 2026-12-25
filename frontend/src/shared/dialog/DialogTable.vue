<script setup lang="ts" generic="T extends object">
defineProps<{ rows: T[]; title?: string }>()
defineOptions({ inheritAttrs: false })
</script>

<template>
  <div class="dialog-table">
    <header v-if="title || $slots.actions"><strong>{{ title }}</strong><slot name="actions" /></header>
    <ElTable max-height="45vh" v-bind="$attrs" :data="rows">
      <slot />
      <template v-if="$slots.append" #append><slot name="append" /></template>
    </ElTable>
  </div>
</template>

<style scoped>
.dialog-table { min-width: 0; overflow: hidden; border: 1px solid var(--erp-border); border-radius: 10px; }
header { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; }
</style>
