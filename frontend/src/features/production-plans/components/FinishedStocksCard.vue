<script setup lang="ts">
import { formatFactoryCode } from '@/shared/format/factoryCode'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import { computed, ref } from 'vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { localFilter } from '@/shared/table/localFilter'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { querySalesStocks } from '../api/salesDispatch'
import { usePage } from '../api/usePage'
import PageControls from './PageControls.vue'

const props = defineProps<{ refreshVersion?: number; orderNo?: string; orderItemId?: number }>()
const page = usePage((cursor, number) => querySalesStocks(cursor, number, props.orderNo, props.orderItemId),
  [() => props.refreshVersion, () => props.orderNo, () => props.orderItemId])
const keyword = ref('')
const rows = computed(() => localFilter(page.rows.value, keyword.value, ['warehouse_name', 'warehouse_code', 'item_name', 'product_code', 'version', 'edition']))
</script>
<template>
  <DataTableCard v-model:search="keyword" search-placeholder="本页搜仓位、产品或版本">
    <template #title>成品库存</template>
    <template #actions><ElButton :loading="page.loading.value" @click="page.refresh">刷新</ElButton></template>
    <ResizableTable :width-key="orderItemId ? 'sales.select-stocks' : 'sales.finished-stocks'"
      :empty-text="orderItemId && !keyword ? '暂无匹配的可用成品' : '暂无数据'" :data="rows" row-key="stock_in_warehouse_id" v-loading="page.loading.value">
      <ElTableColumn prop="warehouse_name" label="仓位" min-width="118" />
      <ElTableColumn label="厂编" min-width="160" class-name="data-reference">
        <template #default="{ row }">{{ formatFactoryCode(row) }}</template>
      </ElTableColumn>
      <ElTableColumn prop="item_name" label="产品" min-width="150" class-name="data-primary" />
      <ElTableColumn v-if="!orderItemId" label="库存 / 占用" min-width="130" align="right">
        <template #default="{ row }"><QuantityPair :actual="row.quantity" :total="row.reserved_quantity" /></template>
      </ElTableColumn>
      <ElTableColumn align="right" class-name="data-metric" :label="$slots.available ? '可划拨' : '可用'">
        <template #default="{ row }">
          <slot name="available" :stock="row">{{ row.available_quantity }}</slot>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="$slots.actions" label="操作" width="90">
        <template #default="{ row }"><slot name="actions" :stock="row" /></template>
      </ElTableColumn>
    </ResizableTable>
    <PageControls :page="page" />
  </DataTableCard>
</template>
