<script setup lang="ts">
import { ref } from 'vue'
import { formatTimeCell } from '@/shared/format/dateTime'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { usePage } from '../api/usePage'
import { queryShipments, shipmentStateLabels, type Shipment } from '../api/salesDispatch'
import PageControls from './PageControls.vue'
import ShipmentActions from './ShipmentActions.vue'

const props = defineProps<{ refreshVersion: number }>()
const emit = defineEmits<{ changed: [] }>()
const orderNo = ref('')
const state = ref<Shipment['state']>()
const page = usePage((cursor, pageNumber) => queryShipments(orderNo.value, state.value, cursor, pageNumber), [orderNo, state, () => props.refreshVersion])
const { rows, loading } = page
</script>

<template>
  <DataTableCard v-model:search="orderNo" search-placeholder="完整客户单号">
    <template #title>销售出库单</template>
    <template #actions><ElButton :loading="loading" @click="page.refresh">刷新</ElButton></template>
    <template #filters>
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
            <ElTableColumn prop="product_code" label="厂编" />
            <ElTableColumn prop="version" label="版本" />
            <ElTableColumn prop="edition" label="版号" />
            <ElTableColumn prop="quantity" label="数量" />
          </ElTable>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="no" label="出库单号" min-width="150" />
      <ElTableColumn prop="order_no" label="客户单号" min-width="130" />
      <ElTableColumn prop="customer_name" label="客户" min-width="155" />
      <ElTableColumn v-if="rows.some(row => row.sender_name)" prop="sender_name" label="发货方" min-width="120" />
      <ElTableColumn label="状态"><template #default="{ row }">{{ shipmentStateLabels[(row as Shipment).state] }}</template></ElTableColumn>
      <ElTableColumn prop="created_at" label="开单时间" width="166" :formatter="formatTimeCell" />
      <ElTableColumn prop="confirmed_at" label="出库时间" width="166" :formatter="formatTimeCell" />
      <ElTableColumn label="操作" width="170">
        <template #default="{ row }">
          <ShipmentActions :row="row" @changed="emit('changed')" />
        </template>
      </ElTableColumn>
    </ResizableTable>
    <PageControls :page="page" />
  </DataTableCard>
</template>
