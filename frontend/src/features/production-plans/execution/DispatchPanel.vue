<script setup lang="ts">
import PlanActionButton from '../components/PlanActionButton.vue'
import ProductCell from '../components/ProductCell.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { computed, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { readRows } from '../api/materials'
import { usePage } from '../api/usePage'
import PagedTableCard from '../components/PagedTableCard.vue'
import MainInspectionDialog from './MainInspectionDialog.vue'
import DispatchDialog from './DispatchDialog.vue'
import ExecutionList from './ExecutionList.vue'
import { OperationDialog } from '@/shared/dialog'
import { useWorkshopAction, type DispatchMaterial } from './workshop'

const { hasPermission: can } = useAuthStore()
const search = ref('')
const selected = ref<DispatchMaterial>()
const inspecting = ref<DispatchMaterial>()
const resultNo = ref<string>()
const rechecking = ref<DispatchMaterial>()
const returnNo = ref<string>()
const receipt = computed(() => rechecking.value?.stamp_returns.find(row => row.result_no === returnNo.value))
const { saving, error, save } = useWorkshopAction()

function canRepair(row: DispatchMaterial) {
  return row.status === 'published' && row.main_repair_results.length > 0 && can('repair:assign')
}

function canRecheck(row: DispatchMaterial) {
  return row.status === 'published' && row.stamp_returns.length > 0 && can('stamp:reinspect')
}

function openRecheck(row: DispatchMaterial) {
  error.value = ''
  returnNo.value = row.stamp_returns.length === 1 ? row.stamp_returns[0]?.result_no : undefined
  rechecking.value = row
}

async function submitRecheck() {
  if (!receipt.value || saving.value) return false
  const { result_no, quantity } = receipt.value
  const result = await save('/workshop/stamp-reinspections', '已开送检单，请到「物料交接」发出', { quantity }, { result_no })
  if (result) saved()
  return !!result
}

function repair(material: DispatchMaterial, result: string) {
  resultNo.value = result
  selected.value = material
}

function canExpand(row: DispatchMaterial) {
  return row.work_status === 'processing' || row.work_status === 'pending_inspection'
    || (row.work_status === 'pending_repair' && !row.main_repair_results.length)
}

function completedProcessNames(row: DispatchMaterial) {
  return row.completed_processes.map(code => row.process_names[code] || code).join(' → ') || '—'
}

function close() {
  selected.value = undefined
  inspecting.value = undefined
  rechecking.value = undefined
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
    <ResizableTable width-key="dispatch.materials" :data="materials.rows.value" v-loading="materials.loading.value" row-key="row_key" max-height="640"
      :row-expandable="canExpand" empty-text="暂无工序内物料">
      <ElTableColumn v-if="can('material:view')" type="expand" width="44">
        <template #default="{ row }">
          <div class="material-details">
            <ExecutionList :key="row.row_key" :material="row" @changed="saved" />
          </div>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="plan_no" label="计划号" class-name="data-reference" min-width="150">
        <template #default="{ row }">{{ row.plan_no }} <ElTag v-if="row.frozen" type="warning" size="small">已冻结</ElTag></template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="165">
        <template #default="{ row }"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="135">
        <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" class-name="data-metric" align="right" label="数量" min-width="105" />
      <ElTableColumn label="已加工" min-width="150">
        <template #default="{ row }">{{ completedProcessNames(row) }}</template>
      </ElTableColumn>
      <ElTableColumn label="操作" :show-overflow-tooltip="false" :width="materials.rows.value.some(item => canRepair(item) && canRecheck(item)) ? 135 : 90" fixed="right">
        <template #default="{ row }">
          <PlanActionButton v-if="row.dispatch_ready && can('grinding:assign')" link :frozen="row.frozen"
            :disabled="materials.loading.value || !row.selectable" @click="selected = row">派工</PlanActionButton>
          <PlanActionButton :frozen="row.frozen" v-else-if="row.status === 'published' && row.main_targets.length && can('grinding:main-inspection')" link
            :disabled="materials.loading.value" @click="inspecting = row">送检</PlanActionButton>
          <template v-else-if="canRepair(row) || canRecheck(row)">
            <ElButton v-if="canRepair(row) && row.main_repair_results.length === 1" link type="primary"
              :disabled="materials.loading.value" @click="repair(row, row.main_repair_results[0])">返修</ElButton>
            <ElDropdown v-else-if="canRepair(row)" trigger="click" :disabled="materials.loading.value" @command="repair(row, $event)">
              <ElButton link type="primary">选择返修</ElButton>
              <template #dropdown>
                <ElDropdownMenu>
                  <ElDropdownItem v-for="no in row.main_repair_results" :key="no" :command="no">结果 {{ no }}</ElDropdownItem>
                </ElDropdownMenu>
              </template>
            </ElDropdown>
            <ElButton v-if="canRecheck(row)" link type="primary"
              :disabled="materials.loading.value" @click="openRecheck(row)">复检</ElButton>
          </template>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <OperationDialog v-if="rechecking" title="复检" section="返修回料" :model-value="true" :busy="saving"
    :summary="{ 计划号: rechecking.plan_no, 物料: rechecking.item_code + ' · ' + rechecking.item_name }"
    :disabled="!receipt" :submit="submitRecheck" submit-text="确认复检" @closed="close">
    <ElSelect v-if="rechecking.stamp_returns.length > 1" v-model="returnNo" placeholder="选择返修来源">
      <ElOption v-for="row in rechecking.stamp_returns" :key="row.result_no" :value="row.result_no"
        :label="row.result_no + ' · ' + row.quantity + ' 件'" />
    </ElSelect>
    <ElText v-if="receipt">按原质检工序复检 {{ receipt.quantity }} 件</ElText>
    <ElAlert v-if="error" type="error" :title="error" :closable="false" />
  </OperationDialog>
  <MainInspectionDialog v-if="inspecting" :material="inspecting" @close="close" @saved="saved" />
  <DispatchDialog v-if="selected" :material="selected" :result-no="resultNo" @close="close" @saved="saved" />
</template>

<style scoped>
:deep(.el-table__expand-icon.is-disabled) { visibility: hidden; }
.material-details { padding: 12px 16px 16px clamp(12px, 3vw, 44px); background: var(--erp-surface-muted); }
.material-details :deep(.data-table-card__header) { margin-bottom: 10px; }
.material-details :deep(h2) { font-size: 15px; }
</style>
