<script setup lang="ts">
import { FormDialog, DetailDialog, useConfirm } from '@/shared/dialog'
import { operationName } from '@/features/process-designer'
import { ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import PagedTableCard from '../components/PagedTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { localFilter } from '@/shared/table/localFilter'
import { read, useDocuments, useWorkshopAction, errorText, type Inspection, type Submission } from './workshop'
import StaffChoice from './StaffChoice.vue'
import SubmissionDialog from './SubmissionDialog.vue'

const route = useRoute()
const router = useRouter()
const { hasPermission: can } = useAuthStore()
const inspectionStates = {
  pending: '待接收',
  unassigned: '待派检',
  assigned: '待检验',
  inspected: '已检验',
}
const state = ref<keyof typeof inspectionStates | ''>('')
const page = useDocuments<Inspection>(() => '/quality/inspections', () => ({
  state: state.value || undefined,
}), state)
const action = useWorkshopAction()
const { saving, error: actionError } = action
const assigning = ref<Inspection>()
const worker = ref('')
const execution = ref<Submission>()
const confirmAction = useConfirm()
const assignment = ref<{ no: string; inspector_worker_code: string; name: string | null }>()
const { rows, loading, refresh: load } = page

async function transfer(row: Inspection, kind: 'passed' | 'repair') {
  const material = kind === 'repair' ? '返修' : '合格'
  const quantity = kind === 'repair' ? row.repair_quantity : row.passed_quantity
  const accepted = await confirmAction({
    title: material + '回料 · ' + row.no, confirmText: '确认开单',
    message: `为全部${material}料（${quantity} 件）创建回料单？`,
    submit: async () => !!await action.save('/quality/result-transfers', '已开' + material + '回料单，请到「物料交接」发出',
      { result_type: kind }, { result_no: row.inspection_result_no }),
  })
  if (accepted) await load()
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
  return row.received_at ? inspectionStates.unassigned : inspectionStates.pending
}

async function assign() {
  if (!assigning.value || !worker.value) return
  if (await action.save('/quality/inspections/assignments', '派检成功', { inspector_worker_code: worker.value }, { inspection_no: assigning.value.no })) {
    assigning.value = undefined
    await load()
  }
}
function openHandoffs() {
  void router.replace({ query: { ...route.query, view: 'handoffs' } })
}
async function showAssignment(row: Inspection) {
  try {
    const page = await read<{ data: { no: string; inspector_worker_code: string }[] }>('/quality/inspections/assignments', { inspection_no: row.no })
    const job = page.data.find(item => item.no === row.quality_assignment_no)
    assignment.value = job && { ...job, name: row.inspector_name }
    actionError.value = assignment.value ? '' : '未找到派检记录'
  } catch (cause) {
    actionError.value = errorText(cause)
  }
}
const keyword = ref('')
const visibleRows = computed(() => {
  const tickets = rows.value.map(row => {
    const returns = pendingReturns(row)
    return {
      ...row,
      statusText: inspectionStatus(row),
      stage: row.inspection_type === 'main' ? '主流程' : '过程',
      workshop: operationName(row.qc_node_code),
      canReturnPassed: returns.passed && can('qc:good-issue'),
      canReturnRepair: returns.repair && can('qc:repair-original'),
    }
  })
  return localFilter(tickets, keyword.value, [
    'no', 'item_code', 'item_name', 'assignment_no', 'repair_no', 'quality_assignment_no',
    'inspector_name', 'stage', 'workshop', 'statusText',
  ])
})
</script>

<template>
  <PagedTableCard :page="page" title="送检单" v-model:search="keyword" search-placeholder="本页搜单号、物料或检验人">
    <template #filters>
      <ElRadioGroup v-model="state">
        <ElRadioButton value="">全部</ElRadioButton>
        <ElRadioButton v-for="(label, value) in inspectionStates" :key="value" :value="value">{{ label }}</ElRadioButton>
      </ElRadioGroup>
    </template>
    <ElAlert v-if="actionError && !assigning" :title="actionError" type="error" @close="actionError = ''" />
    <ResizableTable width-key="execution.inspections" v-loading="loading" :data="visibleRows" row-key="no"
      :empty-text="keyword.trim() ? '本页无匹配送检单' : '暂无送检单'">
      <ElTableColumn label="送检单" min-width="140">
        <template #default="{ row }">
          <div>{{ row.no }}</div>
          <div v-if="row.assignment_no" class="erp-muted">派工 {{ row.assignment_no }}</div>
          <div v-if="row.repair_no" class="erp-muted">返修 {{ row.repair_no }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="140">
        <template #default="{ row }">
          <div>{{ row.item_name }}</div>
          <div class="erp-muted">{{ row.item_code }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="检验类型" min-width="100">
        <template #default="{ row }">
          <div>{{ row.workshop }}</div>
          <div class="erp-muted">{{ row.stage }}{{ row.repair_no ? ' · 复检' : '' }}</div>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="数量（件）" width="105" align="right" />
      <ElTableColumn label="检验人 / 派检单" min-width="135">
        <template #default="{ row }">
          <div v-if="row.inspector_name">{{ row.inspector_name }}</div>
          <ElButton v-if="row.quality_assignment_no && can(['qc:history','qc:assign','qc:inspect','qc:reinspect'])"
            link type="primary" @click="showAssignment(row)">{{ row.quality_assignment_no }}</ElButton>
          <span v-else>{{ row.quality_assignment_no || '—' }}</span>
        </template>
      </ElTableColumn>
      <ElTableColumn label="检验结果" min-width="165">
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
      <ElTableColumn label="状态" width="95">
        <template #default="{ row }">
          <ElTag size="small" :type="row.statusText === inspectionStates.inspected ? 'success' : 'warning'">{{ row.statusText }}</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn label="操作" fixed="right" width="160">
        <template #default="{ row }">
          <template v-if="row.inspection_result_no">
            <ElButton v-if="row.canReturnPassed" link type="primary" :disabled="saving || loading"
              @click="transfer(row, 'passed')">合格回料</ElButton>
            <ElButton v-if="row.canReturnRepair" link type="primary" :disabled="saving || loading"
              @click="transfer(row, 'repair')">返修回料</ElButton>
            <span v-if="!row.canReturnPassed && !row.canReturnRepair">—</span>
          </template>
          <ElButton v-else-if="row.quality_assignment_no && can(row.repair_no ? 'qc:reinspect' : 'qc:inspect')"
            link type="primary" @click="execution = { kind: 'quality_assignment', no: row.quality_assignment_no, quantity: row.quantity }">录入结果</ElButton>
          <ElButton v-else-if="row.received_at && !row.quality_assignment_no && can('qc:assign')" link type="primary"
            @click="worker = ''; assigning = row; actionError = ''">派检</ElButton>
          <ElButton v-else-if="!row.received_at && can('qc:receive')" link type="primary"
            @click="openHandoffs">物料交接</ElButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <FormDialog v-if="assigning" :model-value="true" :title="'派检 · ' + assigning.no" @closed="assigning = undefined" size="sm" :busy="saving">
    <p>派检数量 {{ assigning.quantity }} 件</p>
    <StaffChoice v-model="worker" kind="workers" :node="assigning.qc_node_code" :workshop="assigning.inspection_workshop_code" piece-only />
    <ElAlert v-if="actionError" :title="actionError" type="error" :closable="false" />
    <template #footer><ElButton type="primary" :loading="saving" :disabled="!worker" @click="assign">确认派检</ElButton></template>
  </FormDialog>
  <DetailDialog v-if="assignment" :model-value="true" :title="'派检单 · ' + assignment.no" @closed="assignment = undefined" size="sm">
    检验人 {{ assignment.name }} · {{ assignment.inspector_worker_code }}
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
