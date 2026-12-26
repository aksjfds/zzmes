<script setup lang="ts">
import { formatFactoryCode } from '@/shared/format/factoryCode'
import TableIdentity from '@/shared/table/TableIdentity.vue'

defineProps<{ product: { product_code: string; finishing_code: string; version: string; product_name?: string | null } }>()
</script>

<template>
  <TableIdentity :primary="formatFactoryCode(product)" :secondary="product.product_name" />
</template>
