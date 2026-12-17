<script setup lang="ts">
import { computed } from 'vue'
import type { ProductEditionDetail } from '../domain/types'
import { toCanvas } from '../domain/productRoute'
import BomEditor from './BomEditor.vue'
import AssemblyBomCard from './AssemblyBomCard.vue'
import ProcessFlowEditor from './ProcessFlowEditor.vue'

const props = defineProps<{ detail: ProductEditionDetail }>()
const flow = computed(() => toCanvas(props.detail))
</script>

<template>
  <div class="product-preview">
    <strong>{{ detail.product_code }} · {{ detail.product_name }} · 版本 {{ detail.version }} / 版号 {{ detail.edition }}</strong>
    <BomEditor :model-value="detail.bom_items" :factory-code="detail.product_code" :product-name="detail.product_name"
      :version-value="detail.version" readonly />
    <AssemblyBomCard :items="detail.assembly_bom_items" :version-value="detail.version" />
    <ProcessFlowEditor :model-value="flow" :bom-items="detail.bom_items" readonly />
  </div>
</template>

<style scoped>
.product-preview { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
</style>
