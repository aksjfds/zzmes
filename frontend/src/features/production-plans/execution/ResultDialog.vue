<script setup lang="ts">
import { DialogSummary, DetailDialog } from '@/shared/dialog'
import { read, type Result } from './workshop'

const props = defineProps<{ resultNo: string; canRepair?: boolean }>()
defineEmits<{ close: []; repair: [] }>()
async function load(signal: AbortSignal) {
  return (await read<{ data: Result }>('/quality/results/detail', { result_no: props.resultNo }, signal)).data
}
</script>
<template>
  <DetailDialog :model-value="true" :title="'判定结果 · ' + resultNo" @closed="$emit('close')" size="md" :load="load" v-slot="{ data: item }">
    <div v-if="item">
      <DialogSummary :items="{
        来源: item.assignment_no ? '派工 ' + item.assignment_no : '主流程质检',
        返修单: item.repair_no || '—', 实际工时: item.actual_work_hours,
        合格: item.passed_quantity, 返修: item.repair_quantity, 报废: item.scrap_quantity, 遗失: item.lost_quantity,
      }" />
      <ElButton v-if="canRepair && item.repair_quantity" type="primary" @click="$emit('repair')">办理返修</ElButton>
    </div>
  </DetailDialog>
</template>
