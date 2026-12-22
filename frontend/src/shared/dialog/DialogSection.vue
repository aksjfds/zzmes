<script setup lang="ts">
defineProps<{ title: string }>()
</script>

<template>
  <section class="dialog-section">
    <header>
      <h3>{{ title }}</h3>
      <slot name="actions" />
    </header>
    <slot />
  </section>
</template>

<style scoped>
.dialog-section { counter-increment: form-section; }
.dialog-section + .dialog-section { margin-top: 24px; padding-top: 24px; border-top: 1px solid var(--erp-border); }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 16px; }
h3 { display: flex; align-items: center; gap: 12px; margin: 0; font-size: 16px; font-weight: 600; }
h3::before {
  content: counter(form-section, decimal-leading-zero);
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: var(--erp-primary-soft);
  color: var(--erp-primary);
  font-size: 12px;
}
</style>
