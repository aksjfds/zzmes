<script setup lang="ts">
import { reactive } from 'vue'
import type { usePage } from '../api/usePage'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'

const props = defineProps<{ page: ReturnType<typeof usePage<unknown>> }>()
const pager = reactive(props.page)
</script>
<template>
  <LoadErrorAlert :message="pager.error" :loading="pager.loading" @retry="pager.refresh" />
  <ElPagination :current-page="pager.current" :page-size="pager.pageSize" :disabled="pager.loading"
    :total="pager.total" :page-count="pager.total == null ? pager.knownPages : undefined"
    :layout="pager.total == null ? 'prev, pager, next' : 'prev, pager, next, total'"
    @update:current-page="pager.goTo" />
</template>
<style scoped>
.el-pagination { margin-top: 20px; max-width: 100%; overflow-x: auto; }
</style>
