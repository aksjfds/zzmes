<script setup lang="ts">
import TableIdentity from '@/shared/table/TableIdentity.vue'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import ProductCell from '../components/ProductCell.vue'
import { DialogSummary, OperationDialog, DetailDialog, DocumentDialog } from '@/shared/dialog'
import ProductionDocumentSheet from '@/shared/printing/ProductionDocumentSheet.vue'
import type { PrintSheet } from '@/shared/printing/sheet'
import { handoffPreview } from '../handoffPreview'
import { operationName } from '@/features/process-designer'
import { ref, computed } from 'vue'
import { useAuthStore } from '@/stores/auth'
import PagedTableCard from '../components/PagedTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { localFilter } from '@/shared/table/localFilter'
import { readDialog, useDocuments, useWorkshopAction, errorText, type Inspection, type Submission } from './workshop'
import StaffChoice from './StaffChoice.vue'
import SubmissionDialog from './SubmissionDialog.vue'

const { hasPermission: can } = useAuthStore()
const inspectionStates = {
  unassigned: '待派检',
  assigned: '待检验',
  inspected: '已检验',
}
const stateOptions = computed(() => Object.entries(inspectionStates).filter(([key]) =>
  key !== 'inspected' || can('qc:history')))
const state = ref<keyof typeof inspectionStates>()
const page = useDocuments<Inspection>(() => '/quality/inspections', () => ({
  state: state.value || undefined,
}), state)
const action = useWorkshopAction()
const { saving, error: actionError } = action
const assigning = ref<Inspection>()
const worker = ref('')
const execution = ref<Submission>()
const returning = ref<{ resultNo: string; sheet: PrintSheet }>()
const assignment = ref<{ no: string; inspector_worker_code: string; name: string | null }>()
const { rows, loading, refresh: load } = page

function previewReturn(row: Inspection) {
  const pending = pendingReturns(row)
  if (!row.inspection_result_no || !(pending.passed || pending.repair)) return
  const material = {
    ...row, source: operationName(row.qc_node_code), destination: operationName(row.source_operation),
  }
  const lines = []
  if (pending.passed && row.passed_quantity) lines.push({ ...material, quantity: row.passed_quantity, result: '合格', next_step: row.passed_next_step })
  if (pending.repair && row.repair_quantity) lines.push({ ...material, quantity: row.repair_quantity, result: '返修', next_step: row.repair_next_step })
  returning.value = {
    resultNo: row.inspection_result_no,
    sheet: handoffPreview('return_transfer', lines, [['送检单', row.no], ['检验结果单', row.inspection_result_no]]),
  }
}

async function sendReturn() {
  if (!returning.value) return false
  return !!await action.save('/quality/result-transfers', '回料单已发出', {}, { result_no: returning.value.resultNo })
}

function pendingReturns(row: Inspection) {
  return {
    passed: row.inspection_type === 'process' && !!row.passed_quantity && !row.passed_transferred,
    repair: !!row.repair_quantity && !row.repair_transferred,
  }
}

function inspectionStatus(row: Inspection) {
  if (row.inspection_result_no) return inspectionStates.inspected
  if (row.quality_assignment_no) return inspectionStates.assigned
  return inspectionStates.unassigned
}

async function assign() {
  if (!assigning.value || !worker.value) return
  if (await action.save('/quality/inspections/assignments', '派检成功', { inspector_worker_code: worker.value }, { inspection_no: assigning.value.no })) {
    assigning.value = undefined
    await load()
  }
}
async function showAssignment(row: Inspection) {
  try {
    const page = await readDialog<{ data: { no: string; inspector_worker_code: string }[] }>('/quality/inspections/assignments', { inspection_no: row.no })
    const job = page.data.find(item => item.no === row.quality_assignment_no)
    assignment.value = job && { ...job, name: row.inspector_name }
    actionError.value = assignment.value ? '' : '未找到派检记录'
  } catch (cause) {
    actionError.value = errorText(cause)
  }
}
const keyword = ref('')
const visibleRows = computed(() => {
  const tickets = rows.value.filter(row => row.received_at).map(row => {
    const returns = pendingReturns(row)
    return {
      ...row,
      statusText: inspectionStatus(row),
      stage: row.inspection_type === 'freeze' ? '冻结转仓' : row.inspection_type === 'main' ? '主流程' : '过程',
      workshop: operationName(row.qc_node_code),
      canReturn: (returns.passed || returns.repair) && can('return:create'),
    }
  })
  return localFilter(tickets, keyword.value, [
    'no', 'product_code', 'product_name', 'version', 'edition', 'item_code', 'item_name', 'assignment_no', 'repair_no', 'quality_assignment_no',
    'inspector_name', 'stage', 'workshop', 'statusText',
  ])
})
</script>

<template>
  <PagedTableCard :page="page" title="送检单" v-model:search="keyword" search-placeholder="本页搜单号、物料或检验人">
    <template #filters>
      <ElSelect v-model="state" clearable placeholder="全部状态" aria-label="送检状态">
        <ElOption v-for="[value, label] in stateOptions" :key="value" :value="value" :label="label" />
      </ElSelect>
    </template>
    <ElAlert v-if="actionError && !assigning && !returning" :title="actionError" type="error" @close="actionError = ''" />
    <ResizableTable width-key="execution.inspections" v-loading="loading" :data="visibleRows" row-key="no"
      :empty-text="keyword.trim() ? '本页无匹配送检单' : '暂无送检单'">
      <ElTableColumn label="送检单" min-width="140">
        <template #default="{ row }">
          <TableIdentity :primary="row.no"
            :secondary="row.repair_no ? '返修 ' + row.repair_no : row.assignment_no ? '派工 ' + row.assignment_no : ''" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="165">
        <template #default="{ row }"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="140">
        <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
      </ElTableColumn>
      <ElTableColumn label="检验类型" min-width="100">
        <template #default="{ row }">
          <TableIdentity :primary="row.workshop" :secondary="row.stage + (row.is_reinspection ? ' · 复检' : '')" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="实收 / 送检" min-width="124" align="right">
        <template #default="{ row }">
          <QuantityPair :actual="row.quantity" :total="row.submitted_quantity" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="检验人 / 派检单" min-width="135">
        <template #default="{ row }">
          <div v-if="row.inspector_name">{{ row.inspector_name }}</div>
          <ElButton v-if="row.quality_assignment_no && can(['qc:history','qc:assign','qc:inspect','qc:reinspect'])"
            link type="primary" @click="showAssignment(row)">{{ row.quality_assignment_no }}</ElButton>
          <span v-else>{{ row.quality_assignment_no || '—' }}</span>
        </template>
      </ElTableColumn>
      <ElTableColumn label="质检结果" min-width="165">
        <template #default="{ row }">
          <div v-if="row.inspection_result_no" class="inspection-results">
            <ElText v-if="row.passed_quantity" type="success">合格 {{ row.passed_quantity }}</ElText>
            <ElText v-if="row.repair_quantity" type="warning">返修 {{ row.repair_quantity }}</ElText>
            <ElText v-if="row.scrap_quantity" type="danger">报废 {{ row.scrap_quantity }}</ElText>
            <ElText v-if="row.lost_quantity" type="info">遗失 {{ row.lost_quantity }}</ElText>
          </div>
          <span v-else class="erp-muted">—</span>
        </template>
      </ElTableColumn>
      <ElTableColumn label="状态" min-width="160">
        <template #default="{ row }">
          <ElTag size="small" :type="row.statusText === inspectionStates.inspected ? 'success' : 'warning'">{{ row.statusText }}</ElTag>
          <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn label="操作" fixed="right" width="160" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <template v-if="row.inspection_result_no">
            <ElButton v-if="row.canReturn" link type="primary" :disabled="saving || loading"
              @click="previewReturn(row)">回料</ElButton>
            <span v-else>—</span>
          </template>
          <ElButton v-else-if="row.quality_assignment_no && can(row.is_reinspection ? 'qc:reinspect' : 'qc:inspect')"
            link type="primary" @click="execution = { kind: 'quality_assignment', no: row.quality_assignment_no, quantity: row.quantity }">录入结果</ElButton>
          <ElButton v-else-if="row.received_at && !row.quality_assignment_no && can('qc:assign')" link type="primary"
            @click="worker = ''; assigning = row; actionError = ''">派检</ElButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <DocumentDialog v-if="returning" title="回料单" cancel-text="返回" submit-text="确认发出"
    :submit="sendReturn" @closed="returning = undefined; actionError = ''" @success="load()">
    <ProductionDocumentSheet :sheet="returning.sheet" />
  </DocumentDialog>
  <OperationDialog section="质检工人"
    :summary="{ 送检单: assigning.no, 派检数量: assigning.quantity + ' 件' }"
    v-if="assigning" :model-value="true" title="派检" @closed="assigning = undefined; actionError = ''" :busy="saving">
    <StaffChoice v-model="worker" kind="workers" :node="assigning.qc_node_code" :workshop="assigning.inspection_workshop_code" piece-only />
    <ElAlert v-if="actionError" :title="actionError" type="error" :closable="false" />
    <template #footer><ElButton type="primary" :loading="saving" :disabled="!worker" @click="assign">确认派检</ElButton></template>
  </OperationDialog>
  <DetailDialog v-if="assignment" :model-value="true" :title="'派检单 · ' + assignment.no" @closed="assignment = undefined" size="sm">
    <DialogSummary :items="{ 检验人: assignment.name, 工号: assignment.inspector_worker_code }" />
  </DetailDialog>
  <SubmissionDialog v-if="execution" :execution="execution" @close="execution = undefined" @saved="execution = undefined; load()" />
</template>

<style scoped>
.inspection-results {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 12px;
}
</style>
