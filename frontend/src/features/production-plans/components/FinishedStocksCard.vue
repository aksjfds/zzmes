<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { computed, ref, watch } from 'vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { localFilter } from '@/shared/table/localFilter'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { querySalesStocks } from '../api/salesDispatch'
import { usePage } from '../api/usePage'
import PageControls from './PageControls.vue'

const props = defineProps<{ refreshVersion?: number; orderNo?: string; orderItemId?: number; productCode?: string }>()
const page = usePage((cursor, number) => querySalesStocks(cursor, number, props.orderNo, props.orderItemId, props.productCode),
  [() => props.refreshVersion, () => props.orderNo, () => props.orderItemId, () => props.productCode])
const keyword = ref('')
watch(() => props.productCode, () => { keyword.value = '' })
const rows = computed(() => localFilter(page.rows.value, keyword.value, ['warehouse_name', 'warehouse_code', 'item_name', 'product_code', 'version', 'edition']))
</script>
<template>
  <DataTableCard :embedded="orderItemId != null" v-model:search="keyword" search-placeholder="本页搜仓位、产品或版本">
    <template #title><slot name="title">成品库存</slot></template>
    <template #actions><RefreshButton :loading="page.loading.value" @refresh="page.refresh" /></template>
    <ResizableTable v-if="!page.error.value" :width-key="orderItemId ? 'sales.select-stocks' : 'sales.finished-stocks'"
      :empty-text="orderItemId && !keyword ? '暂无可用成品' : '暂无数据'" :data="rows" row-key="stock_in_warehouse_id" v-loading="page.loading.value">
      <ElTableColumn prop="warehouse_name" label="仓位" min-width="118" />
      <ElTableColumn label="厂编" min-width="160" class-name="data-reference">
        <template #default="{ row }">{{ formatFactoryCode(row) }}</template>
      </ElTableColumn>
      <ElTableColumn prop="item_name" label="产品" min-width="150" class-name="data-primary" />
      <ElTableColumn align="right" class-name="data-metric" :label="$slots.available ? '可划拨' : '数量'">
        <template #default="{ row }">
          <slot name="available" :stock="row">{{ row.quantity }}</slot>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="$slots.actions" label="操作" fixed="right" width="98" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }"><slot name="actions" :stock="row" /></template>
      </ElTableColumn>
    </ResizableTable>
    <PageControls :page="page" />
  </DataTableCard>
</template>
