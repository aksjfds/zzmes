<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { WORKSHOP_CATALOG_VIEW } from '@/permission/constants'
import { useAuthStore } from '@/stores/auth'
import { departmentNames } from '@/features/production-departments'
import PageHeader from '@/shared/layout/PageHeader.vue'
import ProcessSetCatalog from './components/ProcessSetCatalog.vue'
import WorkshopCatalogPanel from './components/WorkshopCatalogPanel.vue'
import { getApiErrorDetail } from '@/api/request'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { querySetScopes, type SetScope } from './processSets'
import type { CatalogKind } from './api'

const props = defineProps<{ departmentCode: string }>()
const auth = useAuthStore()
const canViewWorkers = computed(() => auth.hasPermission([WORKSHOP_CATALOG_VIEW, 'grinding:workers:manage']))
const canViewProcesses = computed(() => auth.hasPermission([WORKSHOP_CATALOG_VIEW, 'grinding:processes:manage']))
const canViewSets = computed(() => canViewProcesses.value && !['qc', 'warehouse', 'outsource'].includes(props.departmentCode))
const tab = ref<CatalogKind | 'processSets'>(canViewWorkers.value ? 'workers' : 'processes')
const scopes = ref<SetScope[]>([])
const loading = ref(false)
const scopeError = ref('')

async function loadScopes() {
  if (!canViewSets.value) return
  loading.value = true
  scopeError.value = ''
  try {
    scopes.value = await querySetScopes()
  } catch (cause) {
    scopeError.value = getApiErrorDetail(cause)?.message || '适用范围加载失败'
  } finally {
    loading.value = false
  }
}
onMounted(loadScopes)
</script>

<template>
  <main class="catalog">
    <PageHeader :section-name="departmentNames[departmentCode] ?? departmentCode" :page-title="departmentCode === 'outsource' ? '加工商与工艺' : '工人与工艺'" />
    <LoadErrorAlert :message="scopeError" :loading="loading" @retry="loadScopes" />
    <ElTabs v-model="tab" class="workspace-tabs">
      <ElTabPane v-if="canViewWorkers" :label="departmentCode === 'outsource' ? '加工商' : '工人'" name="workers" />
      <ElTabPane v-if="canViewProcesses" label="工艺" name="processes" />
      <ElTabPane v-if="canViewSets && scopes.length" label="工艺集合" name="processSets" />
    </ElTabs>
    <WorkshopCatalogPanel v-if="tab !== 'processSets'" :key="tab" :kind="tab" />
    <ProcessSetCatalog v-else-if="canViewSets && scopes.length" :key="departmentCode"
      :department-code="departmentCode" :scopes="scopes" :can-create="auth.hasPermission('grinding:processes:manage')" />
  </main>
</template>

<style scoped>
.catalog { min-width: 0; max-width: 100%; padding: 32px; box-sizing: border-box; }
@media (max-width: 760px) { .catalog { padding: 24px 16px; } }
</style>
