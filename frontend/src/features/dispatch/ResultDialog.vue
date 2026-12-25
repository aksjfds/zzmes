<script setup lang="ts">
import { assignmentLabel } from '@/features/inventory'
import { operationName } from '@/features/engineering'
import { DialogSection, DialogSummary, DetailDialog } from '@/shared/dialog'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { readDialog, type DispatchMaterial, type Result } from '@/features/execution'

const props = defineProps<{ resultNo: string; material: DispatchMaterial }>()
defineEmits<{ close: [] }>()

async function load(signal: AbortSignal) {
  return (await readDialog<{ data: Result }>('/quality/results/detail', { result_no: props.resultNo }, signal)).data
}

function quantities(item: Result) {
  return [
    { label: '合格', value: item.passed_quantity, type: 'success' },
    { label: '返修', value: item.repair_quantity, type: 'warning' },
    { label: '报废', value: item.scrap_quantity, type: 'danger' },
    { label: '遗失', value: item.lost_quantity, type: 'info' },
  ] as const
}

function resultInfo(item: Result) {
  const info: Record<string, string> = {}
  const pending = props.material.main_repair_quantities[item.no]
    ?? props.material.process_repairs.find(row => row.result_no === item.no)?.quantity
  if (pending != null) info.待返修 = pending + ' 件'
  if (item.inspection_no) {
    info.送检单 = item.inspection_no
    info.检验工序 = operationName(item.qc_node_code || '')
    if (item.inspector_name) info.检验人 = item.inspector_name
    if (item.submitted_quantity != null) info.送检 = item.submitted_quantity + ' 件'
    if (item.received_quantity != null) info.实收 = item.received_quantity + ' 件'
  }
  if (item.process_name) info.工艺 = item.process_name
  if (item.worker_name) info[props.material.operation_node_code === 'OP-OUTSOURCE' ? '加工商' : '工人'] = item.worker_name
  if (item.actual_work_hours != null) info.实际工时 = Number(item.actual_work_hours) + ' 小时'
  if (item.assignment_no) info[assignmentLabel(props.material.operation_node_code)] = item.assignment_no
  if (item.repair_no) info.返修单 = item.repair_no
  info.结果单 = item.no
  return info
}

function resultType(item: Result) {
  if (!item.inspection_no) return '直接录入'
  if (item.is_reinspection) return '复检'
  if (item.inspection_type === 'freeze') return '冻结转仓'
  return item.inspection_type === 'process' ? '过程质检' : '主流程质检'
}
</script>

<template>
  <DetailDialog :key="resultNo" title="查看结果" @closed="$emit('close')" size="md" :load="load" v-slot="{ data: item }">
    <template v-if="item">
      <DialogSummary :items="{
        计划号: material.plan_no, 厂编: formatFactoryCode(material), 品名: material.product_name,
        物料: material.item_code + ' · ' + material.item_name, 工序: operationName(material.operation_node_code),
        录入时间: formatBusinessDateTime(item.created_at),
      }" />
      <DialogSection :title="resultType(item)">
        <template #actions>
          <strong>合计 {{ item.passed_quantity + item.repair_quantity + item.scrap_quantity + item.lost_quantity }} 件</strong>
        </template>
        <div class="counts">
          <div v-for="count in quantities(item)" :key="count.label">
            <span>{{ count.label }}</span>
            <ElText :type="count.value ? count.type : 'info'">{{ count.value }}</ElText>
          </div>
        </div>
      </DialogSection>
      <DialogSection title="明细">
        <DialogSummary class="result-info" :items="resultInfo(item)" />
      </DialogSection>
    </template>
  </DetailDialog>
</template>

<style scoped>
.counts {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}
.counts > div {
  display: grid;
  gap: 6px;
  padding: 14px;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  color: var(--erp-text-secondary);
  font-size: 13px;
}
.counts .el-text { font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.result-info { margin-bottom: 0; }
@media (max-width: 600px) {
  .counts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
