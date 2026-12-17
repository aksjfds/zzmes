<script setup lang="ts">
import { useDialogRequest } from '@/shared/dialog'
import { onMounted, ref } from 'vue'
import { ProductDesignPreview, queryProductEdition, type ProductEditionKey, type ProductEditionDetail } from '@/features/process-designer'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { getApiErrorDetail } from '@/api/request'

const props = defineProps<{ item: ProductEditionKey }>()
const design = ref<ProductEditionDetail>()
const loading = ref(false)
const error = ref('')
const start = useDialogRequest()
async function load() {
  const signal = start()
  loading.value = true
  error.value = ''
  try {
    const result = await queryProductEdition(props.item, signal)
    if (!signal.aborted) design.value = result
  } catch (cause) {
    if (!signal.aborted) error.value = getApiErrorDetail(cause)?.message || '计划产品设计加载失败'
  } finally { if (!signal.aborted) loading.value = false }
}
onMounted(load)
</script>
<template>
  <section v-loading="loading" class="design-view">
    <LoadErrorAlert :message="error" :loading="loading" @retry="load" />
    <template v-if="design">
      <header><h2>{{ design.product_code }} · {{ design.product_name }} · {{ design.version }} / {{ design.edition }}</h2><ElTag type="info">只读</ElTag></header>
      <ProductDesignPreview :detail="design" />
    </template>
  </section>
</template>
<style scoped>
.design-view { min-height: 180px; } header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 24px; } h2 { margin: 0; font-size: 20px; }
</style>
