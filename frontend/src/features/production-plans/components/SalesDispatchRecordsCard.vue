<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { useSearchTerm } from '@/shared/table/useSearchTerm'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { ref } from 'vue'
import { formatTimeCell } from '@/shared/format/dateTime'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { usePage } from '../api/usePage'
import { queryShipments, shipmentStateLabels, type Shipment } from '../api/salesDispatch'
import PageControls from './PageControls.vue'
import ShipmentActions from './ShipmentActions.vue'

const props = defineProps<{ refreshVersion?: number; readOnly?: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const orderNo = ref('')
const term = useSearchTerm(orderNo)
const state = ref<Shipment['state']>()
const page = usePage((cursor, pageNumber) => queryShipments(term.value, state.value, cursor, pageNumber), [term, state, () => props.refreshVersion])
const { rows, loading } = page
function shipmentQuantity(row: Shipment) {
  return row.lines.reduce((sum, line) => sum + BigInt(line.quantity), 0n).toLocaleString('zh-CN')
}
</script>

<template>
  <DataTableCard v-model:search="orderNo" search-placeholder="完整客户单号">
    <template #title>销售出库单</template>
    <template #actions><RefreshButton :loading="loading" @refresh="page.refresh" /></template>
    <template #filters>
      <slot name="filters" />
      <ElFormItem><ElSelect v-model="state" clearable placeholder="全部状态">
        <ElOption v-for="(label, code) in shipmentStateLabels" :key="code" :value="code" :label="label" />
      </ElSelect></ElFormItem>
    </template>
    <ResizableTable width-key="sales.shipments" :data="rows" row-key="no" v-loading="loading">
      <ElTableColumn type="expand">
        <template #default="{ row }">
          <ElTable :data="row.lines" row-key="id">
            <ElTableColumn prop="order_line_no" label="订单行" width="82" />
            <ElTableColumn prop="customer_product_code" label="客编" min-width="130" />
            <ElTableColumn prop="warehouse_name" label="仓位" min-width="110" />
            <ElTableColumn label="厂编" min-width="160" class-name="data-reference">
              <template #default="{ row }">{{ formatFactoryCode(row) }}</template>
            </ElTableColumn>
            <ElTableColumn prop="quantity" label="数量" align="right" class-name="data-metric" />
          </ElTable>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="no" class-name="data-reference" label="出库单号" min-width="150" />
      <ElTableColumn prop="order_no" label="客户单号" min-width="130" />
      <ElTableColumn prop="customer_name" label="客户" min-width="155" />
      <ElTableColumn v-if="rows.some(row => row.sender_name)" prop="sender_name" label="发货方" min-width="120" />
      <ElTableColumn label="出库数量" align="right" min-width="110" class-name="data-metric">
        <template #default="{ row }">{{ shipmentQuantity(row) }}</template>
      </ElTableColumn>
      <ElTableColumn label="状态" width="95">
        <template #default="{ row }">
          <ElTag :type="row.state === 'confirmed' ? 'success' : 'warning'" size="small">{{ shipmentStateLabels[(row as Shipment).state] }}</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="created_at" label="开单时间" width="166" :formatter="formatTimeCell" />
      <ElTableColumn prop="confirmed_at" label="出库时间" width="166" :formatter="formatTimeCell" />
      <ElTableColumn v-if="!readOnly" label="操作" width="170" fixed="right" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <ShipmentActions :row="row" @changed="emit('changed')" />
        </template>
      </ElTableColumn>
    </ResizableTable>
    <PageControls :page="page" />
  </DataTableCard>
</template>
