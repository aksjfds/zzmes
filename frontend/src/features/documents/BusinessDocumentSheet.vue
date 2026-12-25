<script setup lang="ts">
import { computed } from 'vue'
import ProductionDocumentSheet from '@/shared/printing/ProductionDocumentSheet.vue'
import type { DocumentData } from '@/features/inventory'
import { businessSheet } from './businessSheet'

const props = defineProps<{ record: DocumentData }>()
const sheet = computed(() => businessSheet(props.record))
</script>

<template>
  <ProductionDocumentSheet :sheet="sheet" />
</template>
