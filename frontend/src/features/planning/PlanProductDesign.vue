<script setup lang="ts">
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { DialogSummary, useDialogRequest } from '@/shared/dialog'
import { onMounted, ref } from 'vue'
import {
  ProductDesignPreview,
  queryProductVersion,
  type ProductVersionKey,
  type ProductVersionDetail,
} from '@/features/engineering'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { getApiErrorDetail } from '@/shared/api/request'

const props = defineProps<{ item: ProductVersionKey }>()
const design = ref<ProductVersionDetail>()
const loading = ref(false)
const error = ref('')
const start = useDialogRequest()
async function load() {
  const signal = start()
  loading.value = true
  error.value = ''
  try {
    const result = await queryProductVersion(props.item, signal, 'dialog')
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
      <DialogSummary :items="{ 厂编: formatFactoryCode(design), 产品: design.product_name, 权限: '只读' }" />
      <ProductDesignPreview :detail="design" />
    </template>
  </section>
</template>
<style scoped>
.design-view { min-height: 180px; }
</style>
