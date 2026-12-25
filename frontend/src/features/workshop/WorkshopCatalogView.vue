<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { PROCESS_ROUTE } from '@/app/permission/constants'
import { useAuthStore } from '@/app/stores/auth'
import { departmentNames } from '@/features/organization'
import PageHeader from '@/shared/layout/PageHeader.vue'
import ProcessSetCatalog from './components/ProcessSetCatalog.vue'
import WorkshopCatalogPanel from './components/WorkshopCatalogPanel.vue'
import { getApiErrorDetail } from '@/shared/api/request'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { querySetScopes, type SetScope } from './processSets'
import type { CatalogKind } from './api'

const props = defineProps<{ departmentCode: string }>()
const auth = useAuthStore()
const showWorkers = computed(() => auth.hasPermission(['grinding:workers:view', 'grinding:workers:add']))
const showProcesses = computed(() => auth.hasPermission(['grinding:processes:view', 'grinding:processes:add']))
const canViewSets = computed(() => auth.hasPermission(PROCESS_ROUTE.view))
const canCreateSets = computed(() => auth.hasPermission(PROCESS_ROUTE.create))
const showSets = computed(() => canViewSets.value || canCreateSets.value)
const tab = ref<CatalogKind | 'processSets'>(showWorkers.value ? 'workers' : showProcesses.value ? 'processes' : 'processSets')
const processRevision = ref(0), routeVersion = ref(0)
watch([tab, processRevision], () => {
  if (tab.value === 'processSets') routeVersion.value = processRevision.value
})
const scopes = ref<SetScope[]>([])
const loading = ref(false)
const scopeError = ref('')

async function loadScopes() {
  if (!showSets.value) return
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
    <ElTabs :key="departmentCode" v-model="tab" class="workspace-tabs">
      <ElTabPane v-if="showWorkers" :label="departmentCode === 'outsource' ? '加工商' : '工人'" name="workers" lazy>
        <WorkshopCatalogPanel kind="workers" />
      </ElTabPane>
      <ElTabPane v-if="showProcesses" label="工艺" name="processes" lazy>
        <WorkshopCatalogPanel kind="processes" @changed="processRevision++" />
      </ElTabPane>
      <ElTabPane v-if="showSets && scopes.length" label="工艺路线" name="processSets" lazy>
        <ProcessSetCatalog :department-code="departmentCode" :scopes="scopes" :can-view="canViewSets"
          :can-create="canCreateSets" :refresh-version="routeVersion" />
      </ElTabPane>
    </ElTabs>
  </main>
</template>

<style scoped>
.catalog { min-width: 0; max-width: 100%; padding: 32px; box-sizing: border-box; }
@media (max-width: 760px) { .catalog { padding: 24px 16px; } }
</style>
