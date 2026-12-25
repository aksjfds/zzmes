<script setup lang="ts">
import { computed } from 'vue'
import { operationName } from '@/features/engineering'
import { ProductCell } from '@/features/production-ui'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import type { ProductionScope, ReportPage } from './reports'

const props = defineProps<{ type: ProductionScope['report_type']; data: ReportPage['data'] }>()
const metrics = [
  ['assigned_quantity', '派工'], ['repair_quantity', '返修派工'], ['processing_quantity', '加工提交'],
  ['sent_quantity', '送检'], ['inspection_received_quantity', '质检实收'], ['result_quantity', '结果登记'],
  ['recheck_quantity', '复检'], ['passed_quantity', '累计合格'], ['repair_result_quantity', '累计返修'],
  ['scrap_quantity', '累计报废'], ['lost_quantity', '遗失'],
] as const
const rows = computed(() => props.data.map(row => ({
  ...row,
  kind: row.plan_type === 'production' ? '生产' : '备料',
  operation: row.operation_node_code ? operationName(String(row.operation_node_code)) : '—',
  planned: props.type === 'summary' ? row.quantity : row.task_quantity,
})))
</script>

<template>
  <ResizableTable :width-key="'reports.' + type" :data="rows" empty-text="无匹配记录" max-height="560">
    <ElTableColumn v-if="type === 'department'" type="expand" width="46">
      <template #default="{ row }">
        <div class="metrics">
          <ElTable stripe :data="[row]">
            <ElTableColumn v-for="[key, label] in metrics" :key="key" :prop="key" :label="label"
              :min-width="label.length > 2 ? 90 : 72" align="right" class-name="data-metric" />
          </ElTable>
        </div>
      </template>
    </ElTableColumn>
    <ElTableColumn label="计划号" min-width="125">
      <template #default="{ row }">
        <TableIdentity :primary="row.plan_no" :secondary="row.kind" />
        <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag>
      </template>
    </ElTableColumn>
    <ElTableColumn label="客户 / 客户单号" min-width="145">
      <template #default="{ row }"><TableIdentity :primary="row.customer_name || row.order_no || '—'" :secondary="row.order_no" /></template>
    </ElTableColumn>
    <ElTableColumn label="厂编" min-width="130">
      <template #default="{ row }"><ProductCell :product="row" /></template>
    </ElTableColumn>
    <ElTableColumn label="物料" min-width="130">
      <template #default="{ row }"><TableIdentity :primary="row.item_name || row.item_code" :secondary="row.item_code" /></template>
    </ElTableColumn>
    <ElTableColumn v-if="type === 'department'" prop="operation" label="工序" min-width="80" />
    <ElTableColumn label="订单交期" min-width="115">
      <template #default="{ row }">{{ row.delivery_date || '—' }}</template>
    </ElTableColumn>
    <ElTableColumn v-if="type === 'department'" label="交料日期" min-width="115">
      <template #default="{ row }">{{ row.due_date || '—' }}</template>
    </ElTableColumn>
    <ElTableColumn v-else label="订单数" min-width="95" align="right" class-name="data-metric">
      <template #default="{ row }">{{ row.order_quantity?.toLocaleString('zh-CN') ?? '—' }}</template>
    </ElTableColumn>
    <ElTableColumn :label="type === 'summary' ? '已入库 / 计划数' : '完成数 / 计划数'" min-width="150" align="right">
      <template #default="{ row }"><QuantityPair :actual="row.completed_quantity" :total="row.planned" /></template>
    </ElTableColumn>
  </ResizableTable>
</template>

<style scoped>
.metrics { padding: 12px 20px; }
</style>
