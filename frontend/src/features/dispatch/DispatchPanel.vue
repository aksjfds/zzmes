<script setup lang="ts">
import { useSearchTerm } from '@/shared/table/useSearchTerm'
import { PlanActionButton, ProductCell, usePage, PagedTableCard } from '@/features/production-ui'
import CompletedProcessTags from '@/shared/table/CompletedProcessTags.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { computed, ref } from 'vue'
import { useAuthStore } from '@/app/stores/auth'
import { readRows } from '@/features/inventory'
import MainInspectionDialog from './MainInspectionDialog.vue'
import DispatchDialog from './DispatchDialog.vue'
import ResultDialog from './ResultDialog.vue'
import { ProductionDocumentPrintDialog } from '@/features/documents'
import DispositionButton from './DispositionButton.vue'
import {
  SubmissionDialog,
  inspectionPreview,
  useWorkshopAction,
  type DispatchMaterial,
  type ProcessRepair,
  type Submission,
} from '@/features/execution'
import ExecutionList from './ExecutionList.vue'
import { OperationDialog } from '@/shared/dialog'

const auth = useAuthStore()
const { hasPermission: can } = auth
const search = ref('')
const term = useSearchTerm(search)
const selected = ref<DispatchMaterial>()
const submission = ref<Submission>()
const inspectionNo = ref<string>()
const inspecting = ref<DispatchMaterial>()
const resultNo = ref<string>()
const viewing = ref<{ material: DispatchMaterial; no: string }>()
const processRepair = ref<{ material: DispatchMaterial; detail: ProcessRepair }>()
const rechecking = ref<DispatchMaterial>()
const returnNo = ref<string>()
const receipt = computed(() => rechecking.value?.stamp_returns.find(row => row.result_no === returnNo.value))
const { saving, error, save } = useWorkshopAction()

function repairNumber(row: DispatchMaterial) {
  return row.process_repairs[0]?.result_no ?? row.main_repair_results[0]
}

function openRecheck(row: DispatchMaterial, number: string) {
  error.value = ''
  returnNo.value = number
  rechecking.value = row
}

function previewRecheck() {
  if (!rechecking.value || !receipt.value) return false
  const { quantity, result_no, qc_node_code } = receipt.value
  return inspectionPreview(rechecking.value, quantity, qc_node_code, [['检验结果单', result_no]])
}

async function submitRecheck() {
  if (!receipt.value || saving.value) return false
  const { result_no, quantity } = receipt.value
  const result = await save('/workshop/stamp-reinspections', '送检单已发出', { quantity }, { result_no })
  if (result) saved()
  return !!result
}

function repair(material: DispatchMaterial, no: string) {
  const detail = material.process_repairs.find(item => item.result_no === no)
  if (detail) {
    processRepair.value = { material, detail }
    return
  }
  resultNo.value = no
  selected.value = material
}

function canExpand(row: DispatchMaterial) {
  return !!row.components?.length || row.has_executions
}

function completedProcessNames(row: DispatchMaterial) {
  return row.completed_processes.map(code => row.process_names[code] || code)
}

function close() {
  submission.value = undefined
  processRepair.value = undefined
  selected.value = undefined
  inspecting.value = undefined
  rechecking.value = undefined
  resultNo.value = undefined
}

const materials = usePage<DispatchMaterial>((cursor, page_number) =>
  readRows<DispatchMaterial>('/workshop/assignments/materials', {
    cursor, page_number, limit: 20, keyword: term.value, repair_only: false,
  }), [term], 20, 'dispatch')

const assemblyOnly = computed(() => materials.rows.value.length > 0
  && materials.rows.value.every(row => row.components?.length || row.operation_node_code === 'OP-ASSEMBLY'))

const repairSearch = ref('')
const repairTerm = useSearchTerm(repairSearch)
const repairs = usePage<DispatchMaterial>((cursor, page_number) =>
  readRows<DispatchMaterial>('/workshop/assignments/materials', {
    cursor, page_number, limit: 20, keyword: repairTerm.value, repair_only: true,
  }), [repairTerm], 20, 'dispatch')

function saved() {
  close()
  void materials.refresh()
  void repairs.refresh()
}
</script>

<template>
  <PagedTableCard :page="materials" title="物料" v-model:search="search" search-placeholder="计划号 / 厂编 / 物料">
    <ResizableTable width-key="dispatch.materials" :data="materials.rows.value" v-loading="materials.loading.value" row-key="row_key" max-height="640"
      preserve-expanded-content :row-expandable="canExpand" empty-text="暂无工序内物料">
      <ElTableColumn v-if="can('material:view') && materials.rows.value.some(canExpand)" type="expand" width="44">
        <template #default="{ row, expanded }">
          <div class="material-details">
            <ElTable stripe v-if="row.components?.length" :data="row.components" row-key="item_code" max-height="280">
              <ElTableColumn label="配件" min-width="180">
                <template #default="{ row: part }">
                  <TableIdentity :primary="part.item_name" :secondary="part.item_code" />
                </template>
              </ElTableColumn>
              <ElTableColumn prop="unit_usage" label="单套用量" align="right" min-width="95" />
              <ElTableColumn prop="quantity" label="数量" align="right" min-width="95" />
              <ElTableColumn label="可用" align="right" min-width="95">
                <template #default="{ row: part }">
                  <ElText v-if="part.available < part.unit_usage" type="warning">{{ part.available }}</ElText>
                  <template v-else>{{ part.available }}</template>
                </template>
              </ElTableColumn>
            </ElTable>
            <!-- 配件随主表返回，只有在工单据才按需查询。 -->
            <KeepAlive>
              <ExecutionList v-if="expanded && row.has_executions && canExpand(row)"
                :key="row.row_key" :material="row" @changed="saved" />
            </KeepAlive>
          </div>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="plan_no" label="计划号" class-name="data-reference" min-width="150">
        <template #default="{ row }">{{ row.plan_no }} <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag></template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="165">
        <template #default="{ row }"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn :label="assemblyOnly ? '装配体' : '物料'" min-width="180">
        <template #default="{ row }">
          <TableIdentity :primary="row.item_name" :secondary="row.item_code" />
        </template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" class-name="data-metric" align="right" label="数量" min-width="105">
        <template #default="{ row }">{{ row.quantity }}{{ row.components?.length ? ' 套' : '' }}</template>
      </ElTableColumn>
      <ElTableColumn prop="dispatchable_quantity" label="可派工" class-name="data-metric" align="right" min-width="105">
        <template #default="{ row }">{{ row.dispatchable_quantity }}{{ row.components?.length ? ' 套' : '' }}</template>
      </ElTableColumn>
      <ElTableColumn label="已加工" min-width="150">
        <template #default="{ row }">
          <CompletedProcessTags :names="completedProcessNames(row)" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="操作" width="90" fixed="right" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <template v-if="row.active_repair">
            <DispositionButton v-if="!row.active_repair.inspection_no" :execution="row.active_repair" :material="row" @open="submission = $event" />
            <ElButton v-else-if="can(['handoff:view', 'grinding:assignment-issue', 'grinding:main-inspection', 'repair:return', 'stamp:reinspect'])"
              link type="primary" :disabled="materials.loading.value" @click="inspectionNo = row.active_repair.inspection_no">
              查看送检单
            </ElButton>
            <span v-else>已送检</span>
          </template>
          <PlanActionButton v-if="row.dispatch_ready && can('grinding:assign')" link :frozen="row.frozen"
            :disabled="materials.loading.value || !row.selectable" @click="selected = row">派工</PlanActionButton>
          <PlanActionButton :frozen="row.frozen" v-else-if="row.status === 'published' && row.main_targets.length && can('grinding:main-inspection')" link
            :disabled="materials.loading.value" @click="inspecting = row">送检</PlanActionButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <PagedTableCard class="repair-card" :page="repairs" title="返修" v-model:search="repairSearch" search-placeholder="计划号 / 厂编 / 物料">
    <ResizableTable width-key="dispatch.repairs" :data="repairs.rows.value" v-loading="repairs.loading.value"
      row-key="row_key" max-height="640" empty-text="暂无返修物料">
      <ElTableColumn prop="plan_no" label="计划号" class-name="data-reference" min-width="150">
        <template #default="{ row }">{{ row.plan_no }} <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag></template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="165">
        <template #default="{ row }"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="180">
        <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
      </ElTableColumn>
      <ElTableColumn label="工艺" min-width="120">
        <template #default="{ row }">{{ row.active_repair?.process_name ?? row.process_repairs[0]?.process_name ?? '—' }}</template>
      </ElTableColumn>
      <ElTableColumn :label="auth.user?.department_code === 'outsource' ? '加工商' : '返修工人'" min-width="120">
        <template #default="{ row }">{{ row.active_repair?.worker_name ?? '—' }}</template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="返修数量" class-name="data-metric" align="right" min-width="105" />
      <ElTableColumn label="操作" :width="repairs.rows.value.some(row => row.stamp_returns.length) ? 210 : 160"
        fixed="right" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <template v-if="row.active_repair">
            <DispositionButton v-if="!row.active_repair.inspection_no" :execution="row.active_repair" :material="row" @open="submission = $event" />
            <ElButton v-else-if="can(['handoff:view', 'grinding:assignment-issue', 'grinding:main-inspection', 'repair:return', 'stamp:reinspect'])"
              link type="primary" :disabled="repairs.loading.value" @click="inspectionNo = row.active_repair.inspection_no">
              查看送检单
            </ElButton>
            <span v-else>已送检</span>
          </template>
          <template v-else-if="repairNumber(row)">
            <ElButton v-if="row.status === 'published' && can('repair:assign')" link type="primary"
              :disabled="repairs.loading.value" @click="repair(row, repairNumber(row)!)">返修</ElButton>
            <ElButton v-if="row.status === 'published' && row.stamp_returns.length && can('stamp:reinspect')" link type="primary"
              :disabled="repairs.loading.value" @click="openRecheck(row, repairNumber(row)!)">复检</ElButton>
            <ElButton link type="primary" :disabled="repairs.loading.value"
              @click="viewing = { material: row, no: repairNumber(row)! }">查看结果</ElButton>
          </template>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <OperationDialog v-if="rechecking" title="复检" section="返修物料" :model-value="true" :busy="saving"
    :summary="{
      计划号: rechecking.plan_no, 物料: rechecking.item_code + ' · ' + rechecking.item_name,
      复检数量: receipt ? receipt.quantity + ' 件' : undefined,
    }"
    :disabled="!receipt" :preview="previewRecheck" :submit="submitRecheck" submit-text="确认发出" @closed="close">
    <ElText v-if="receipt">按原质检工序复检</ElText>
    <ElAlert v-if="error" type="error" :title="error" :closable="false" />
  </OperationDialog>
  <SubmissionDialog v-if="submission" :execution="submission" @close="submission = undefined" @saved="saved" />
  <ProductionDocumentPrintDialog v-if="inspectionNo" title="送检单" kind="inspection"
    :number="inspectionNo" @closed="inspectionNo = undefined" />
  <ResultDialog v-if="viewing" :material="viewing.material" :result-no="viewing.no" @close="viewing = undefined" />
  <DispatchDialog v-if="processRepair" :task="{
    id: processRepair.material.task_id, operation_node_code: processRepair.material.operation_node_code,
    item_name: processRepair.material.item_name,
  }" :repair-process="processRepair.detail.process_name" :repair-workshop="processRepair.detail.process_workshop"
    :result-no="processRepair.detail.result_no" @close="close" @saved="saved" />
  <MainInspectionDialog v-if="inspecting" :material="inspecting" @close="close" @saved="saved" />
  <DispatchDialog v-if="selected" :material="selected" :result-no="resultNo" @close="close" @saved="saved" />
</template>

<style scoped>
.repair-card { margin-top: 24px; }
:deep(.el-table__expand-icon.is-disabled) { visibility: hidden; }
.material-details { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; padding: 12px 16px 16px clamp(12px, 3vw, 44px); background: var(--erp-surface-muted); }
.material-details :deep(.data-table-card__header) { margin-bottom: 10px; }
.material-details :deep(h2) { font-size: 15px; }
</style>
