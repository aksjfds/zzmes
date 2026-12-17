<script setup lang="ts">
import { ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { readRows } from '../api/materials'
import { usePage } from '../api/usePage'
import PagedTableCard from '../components/PagedTableCard.vue'
import MainInspectionDialog from './MainInspectionDialog.vue'
import DispatchDialog from './DispatchDialog.vue'
import ExecutionList from './ExecutionList.vue'
import type { DispatchMaterial } from './workshop'

const { hasPermission: can } = useAuthStore()
const search = ref('')
const selected = ref<DispatchMaterial>()
const inspecting = ref<DispatchMaterial>()
const resultNo = ref<string>()
function repair(material: DispatchMaterial, result: string) {
  resultNo.value = result
  selected.value = material
}

function canExpand(row: DispatchMaterial) {
  return row.work_status === 'processing' || row.work_status === 'pending_inspection'
    || (row.work_status === 'pending_repair' && !row.main_repair_results.length)
}

function completedProcessNames(row: DispatchMaterial) {
  return row.completed_processes.map(code => row.process_names[code] || code).join('、') || '—'
}

function close() {
  selected.value = undefined
  inspecting.value = undefined
  resultNo.value = undefined
}

const materials = usePage<DispatchMaterial>((cursor, page_number) =>
  readRows<DispatchMaterial>('/workshop/assignments/materials', {
    cursor, page_number, limit: 20, keyword: search.value.trim(),
  }), [search], 20)

function saved() {
  close()
  void materials.refresh()
}
</script>

<template>
  <PagedTableCard :page="materials" title="物料" v-model:search="search" search-placeholder="计划号 / 厂编 / 物料">
    <ElTable :data="materials.rows.value" v-loading="materials.loading.value" row-key="row_key" max-height="640"
      :row-expandable="canExpand" empty-text="暂无工序内物料">
      <ElTableColumn v-if="can('material:view')" type="expand" width="44">
        <template #default="{ row }">
          <div class="material-details">
            <ExecutionList :key="row.row_key" :material="row" @changed="saved" />
          </div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="计划号 / 厂编" min-width="155">
        <template #default="{ row }">{{ row.plan_no }}<br>{{ row.product_code }}</template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="135">
        <template #default="{ row }">{{ row.item_code }}<br>{{ row.item_name }}</template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="数量" min-width="105" />
      <ElTableColumn label="已加工" min-width="150">
        <template #default="{ row }">{{ completedProcessNames(row) }}</template>
      </ElTableColumn>
      <ElTableColumn label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <ElButton v-if="row.selectable && can('grinding:assign')" link type="primary" :disabled="materials.loading.value" @click="selected = row">派工</ElButton>
          <ElButton v-else-if="!row.frozen && row.status === 'published' && row.main_targets.length && can('grinding:assignment-issue')" link type="primary"
            :disabled="materials.loading.value" @click="inspecting = row">送检</ElButton>
          <template v-else-if="!row.frozen && row.status === 'published' && row.main_repair_results.length && can('grinding:assign')">
            <ElButton v-if="row.main_repair_results.length === 1" link type="primary"
              :disabled="materials.loading.value" @click="repair(row, row.main_repair_results[0])">返修</ElButton>
            <ElDropdown v-else trigger="click" :disabled="materials.loading.value" @command="repair(row, $event)">
              <ElButton link type="primary">选择返修</ElButton>
              <template #dropdown>
                <ElDropdownMenu>
                  <ElDropdownItem v-for="no in row.main_repair_results" :key="no" :command="no">结果 {{ no }}</ElDropdownItem>
                </ElDropdownMenu>
              </template>
            </ElDropdown>
          </template>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ElTable>
  </PagedTableCard>
  <MainInspectionDialog v-if="inspecting" :material="inspecting" @close="close" @saved="saved" />
  <DispatchDialog v-if="selected" :material="selected" :result-no="resultNo" @close="close" @saved="saved" />
</template>

<style scoped>
:deep(.el-table__expand-icon.is-disabled) { visibility: hidden; }
.material-details { padding: 12px 16px 16px clamp(12px, 3vw, 44px); background: var(--erp-surface-muted); }
.material-details :deep(.data-table-card__header) { margin-bottom: 10px; }
.material-details :deep(h2) { font-size: 15px; }
</style>
