<script setup lang="ts">
import PageHeader from '@/shared/layout/PageHeader.vue'
import CustomerOrdersCard from './CustomerOrdersCard.vue'
</script>

<template>
  <main class="orders-page">
    <PageHeader section-name="业务部" page-title="客户订单" />
    <CustomerOrdersCard />
  </main>
</template>

<style scoped>
.orders-page { padding: 32px; min-width: 0; }
@media (max-width: 760px) { .orders-page { padding: 16px; } }
</style>
