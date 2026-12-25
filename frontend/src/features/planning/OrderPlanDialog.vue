<script setup lang="ts">
import { DetailDialog, DialogSummary, DialogTable } from '@/shared/dialog'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import { queryPlan } from './plans'
import { queryBoard } from './progress'

const props = defineProps<{ planNo: string; itemId?: number; progress?: boolean }>()
const status = { draft: '草稿', published: '已发布', cancelled: '已取消', completed: '已完成' }

async function load(signal: AbortSignal) {
  const plan = props.progress
    ? (await queryBoard({ page: 1, plan_no: props.planNo }, signal)).data.find(row => row.no === props.planNo)
    : await queryPlan('production', props.planNo, signal)
  if (!plan) throw new Error('未找到该计划，请刷新订单列表')
  return {
    summary: {
      计划号: plan.no, 客户单号: plan.order_no, 状态: status[plan.status],
      ...(plan.source_plan_no ? { 来源计划: plan.source_plan_no } : {}),
    },
    items: plan.items.map(item => ({ ...item, factoryCode: formatFactoryCode(item) })),
  }
}
</script>

<template>
  <DetailDialog title="生产计划" :load="load" v-slot="{ data }">
    <DialogSummary v-if="data" :items="data.summary" />
    <DialogTable v-if="data" :rows="data.items" row-key="id" stripe highlight-current-row :current-row-key="itemId">
      <ElTableColumn type="index" label="序号" width="65" />
      <ElTableColumn label="厂编" min-width="180">
        <template #default="{ row }">
          <TableIdentity :primary="row.factoryCode" :secondary="row.product_name" />
          <ElTag v-if="row.frozen" size="small" type="primary">已冻结</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn label="已入库 / 计划数" min-width="155">
        <template #default="{ row }">
          <QuantityPair :actual="row.completed_quantity" :total="row.quantity" />
        </template>
      </ElTableColumn>
    </DialogTable>
  </DetailDialog>
</template>
