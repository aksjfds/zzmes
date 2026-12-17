<script setup lang="ts">
import { ref, watch } from 'vue'
import { DetailDialog } from '@/shared/dialog'
import ProductionDocumentPrintDialog from '../components/ProductionDocumentPrintDialog.vue'
import { useAuthStore } from '@/stores/auth'
import { readRows } from '../api/materials'
import { usePage } from '../api/usePage'
import PagedTableCard from '../components/PagedTableCard.vue'
import type { DispatchMaterial, Execution, Submission } from './workshop'
import DispatchDialog from './DispatchDialog.vue'
import DispositionButton from './DispositionButton.vue'
import SubmissionDialog from './SubmissionDialog.vue'
import ResultDialog from './ResultDialog.vue'

const props = defineProps<{ material: DispatchMaterial }>()
const emit = defineEmits<{ changed: [] }>()
const { hasPermission: can } = useAuthStore()
const submission = ref<Submission>()
const inspectionNo = ref<string>()
const result = ref<Execution>()
const repairing = ref<Execution>()
const page = usePage<Execution>((cursor, page_number) => readRows<Execution>('/workshop/executions', {
  balance_id: props.material.id, cursor, page_number, limit: 20,
}), [], 20)

watch(() => props.material, () => void page.refresh())

function startRepair() {
  repairing.value = result.value
  result.value = undefined
}

function changed() {
  submission.value = undefined
  repairing.value = undefined
  emit('changed')
}
</script>
<template>
  <PagedTableCard :page="page" embedded title="物料明细">
    <ElTable v-loading="page.loading.value" :data="page.rows.value" row-key="no" max-height="300"
      :empty-text="material.selectable ? '暂无单据，可在物料行派工' : '暂无派工或返修单'">
      <ElTableColumn label="单据" min-width="164">
        <template #default="{ row }">
          {{ row.kind === 'repair' ? '返修' : '派工' }} · {{ row.no }}<br>
          <ElText type="info" size="small">{{ row.created_at }}</ElText>
        </template>
      </ElTableColumn>
      <ElTableColumn label="计划 / 加工对象" min-width="160">
        <template #default="{ row }">{{ row.plan_no }}<br>{{ row.item_name }} · {{ row.item_code }}</template>
      </ElTableColumn>
      <ElTableColumn prop="worker_name" :label="material.operation_node_code === 'OP-OUTSOURCE' ? '加工商' : '加工工人'" min-width="104" />
      <ElTableColumn prop="process_name" label="工艺" min-width="105" />
      <ElTableColumn prop="quantity" label="整单件数" width="92" />
      <ElTableColumn label="状态" min-width="130">
        <template #default="{ row }">
          <ElTag v-if="row.can_repair" type="warning">待返修</ElTag>
          <ElTag v-else-if="row.inspection_result_no" type="success">已判定</ElTag>
          <ElTag v-else-if="row.inspection_no" :type="row.inspection_sent ? 'primary' : 'warning'">
            {{ row.inspection_sent ? '已送检' : '送检待发出' }}
          </ElTag>
          <ElTag v-else>加工中</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn label="操作" width="166" fixed="right">
        <template #default="{ row }">
          <ElButton v-if="row.inspection_result_no" link type="primary" @click="result = row">查看结果</ElButton>
          <ElButton v-else-if="row.inspection_no && (can('handoff:view') || can('department:work-order:view') || can('handoff:history'))"
            link type="primary" @click="inspectionNo = row.inspection_no">查看送检单</ElButton>
          <template v-else-if="!row.inspection_no && can(row.kind === 'repair' ? 'repair:return' : 'grinding:assignment-issue')">
            <DispositionButton :execution="row" @open="submission = $event" />
          </template>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ElTable>
  </PagedTableCard>
  <DetailDialog :model-value="!!inspectionNo" title="送检单" size="md" @closed="inspectionNo = undefined">
    <ProductionDocumentPrintDialog v-if="inspectionNo" kind="inspection" :number="inspectionNo" />
  </DetailDialog>
  <SubmissionDialog v-if="submission" :execution="submission" @close="submission = undefined" @saved="changed" />
  <ResultDialog v-if="result?.inspection_result_no" :result-no="result.inspection_result_no"
    :can-repair="result.can_repair && can('grinding:assign')" @close="result = undefined" @repair="startRepair" />
  <DispatchDialog v-if="repairing" :task="{ id: repairing.task_id, operation_node_code: repairing.operation_node_code, item_name: repairing.item_name }"
    :result-no="repairing.inspection_result_no || undefined" @close="repairing = undefined" @saved="changed" />
</template>
