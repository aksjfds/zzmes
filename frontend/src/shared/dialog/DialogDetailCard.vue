<script setup lang="ts">
defineProps<{ index: number; title?: string; removable?: boolean }>()
defineEmits<{ remove: [] }>()
</script>

<template>
  <section class="detail-row" :class="{ spaced: index > 0 }">
    <div class="detail-card card-motion">
      <header>
        <span>明细 {{ String(index + 1).padStart(2, '0') }}</span>
        <h4 v-if="title">{{ title }}</h4>
        <ElButton v-if="removable" link type="danger" :aria-label="'移除明细 ' + (index + 1)" @click="$emit('remove')">移除</ElButton>
      </header>
      <slot />
    </div>
  </section>
</template>

<style scoped>
.detail-row { display: grid; grid-template-rows: minmax(0, 1fr); overflow-anchor: none; }
.detail-row.spaced { padding-top: 16px; }
@media (prefers-reduced-motion: no-preference) {
  .detail-row {
    --detail-duration: 280ms;
    transition: padding-top var(--detail-duration) ease-in-out;
  }
  .detail-enter-active,
  .detail-leave-active {
    overflow: clip;
    pointer-events: none;
    transition:
      grid-template-rows var(--detail-duration) ease-in-out,
      padding-top var(--detail-duration) ease-in-out,
      opacity var(--erp-motion-control);
  }
  .detail-row.detail-enter-from,
  .detail-row.detail-leave-to { grid-template-rows: minmax(0, 0fr); padding-top: 0; opacity: 0; }
}
.detail-card {
  width: 100%;
  box-sizing: border-box;
  min-width: 0;
  min-height: 0;
  padding: 16px;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  background: var(--erp-surface-muted);
}
.detail-row.invalid .detail-card { border-color: var(--erp-danger); }
header { display: flex; align-items: center; gap: 12px; min-height: 28px; margin-bottom: 14px; }
span { flex-shrink: 0; font-size: 12px; color: var(--erp-text-muted); }
h4 { margin: 0; font-size: 16px; font-weight: 600; overflow-wrap: anywhere; }
.el-button { margin-left: auto; flex-shrink: 0; }
@container (max-width: 480px) {
  .detail-card { padding: 12px; }
  header { flex-wrap: wrap; gap: 8px; }
  h4 { order: 1; width: 100%; }
}
</style>
