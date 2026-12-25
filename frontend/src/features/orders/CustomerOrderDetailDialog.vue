<script setup lang="ts">
import { DetailDialog, DialogSummary, DialogTable } from '@/shared/dialog'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import { getOrder, orderStatusLabels } from './api'

const props = defineProps<{ orderNo: string }>()

async function load(signal: AbortSignal) {
  const order = await getOrder(props.orderNo, signal)
  return {
    summary: {
      客户单号: order.no, 客户: order.customer_name, 状态: orderStatusLabels[order.status],
      订单日期: order.order_date, 交货日期: order.delivery_date,
      ...(order.upstream_no ? { 上游单号: order.upstream_no } : {}),
      ...(order.note ? { 备注: order.note } : {}),
    },
    items: order.items,
  }
}
</script>

<template>
  <DetailDialog title="客户订单" :load="load" v-slot="{ data }">
    <DialogSummary v-if="data" :items="data.summary" />
    <DialogTable v-if="data" :rows="data.items" row-key="id" stripe>
      <ElTableColumn type="index" label="订单行" width="90" />
      <ElTableColumn label="客编" min-width="160">
        <template #default="{ row }">
          <TableIdentity :primary="row.customer_product_code" :secondary="row.note" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="已发货 / 订单数" min-width="160">
        <template #default="{ row }">
          <QuantityPair :actual="row.delivered_quantity" :total="row.quantity" />
        </template>
      </ElTableColumn>
    </DialogTable>
  </DetailDialog>
</template>
