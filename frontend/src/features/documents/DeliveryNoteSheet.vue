<script setup lang="ts">
import { computed } from 'vue'
import ProductionDocumentSheet from '@/shared/printing/ProductionDocumentSheet.vue'
import { deliverySheet } from './deliverySheet'
import type { deliveryNote } from '@/features/inventory'

const props = defineProps<{ note: ReturnType<typeof deliveryNote> }>()
const sheet = computed(() => deliverySheet(props.note))
</script>

<template>
  <ProductionDocumentSheet :sheet="sheet" />
</template>
