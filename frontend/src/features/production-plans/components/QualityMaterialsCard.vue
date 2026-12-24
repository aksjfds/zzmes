<script setup lang="ts">
import ProductCell from './ProductCell.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { computed, ref } from 'vue'
import { localFilter } from '@/shared/table/localFilter'
import { useAuthStore } from '@/stores/auth'
import QualityInboundDialog from '../execution/QualityInboundDialog.vue'
import { readRows, type QualityMaterial } from '../api/materials'
import { usePage } from '../api/usePage'
import { qualityStatus } from '../materialStatus'
import PagedTableCard from './PagedTableCard.vue'

const { hasPermission: can } = useAuthStore()
const selected = ref<QualityMaterial>()
const page = usePage((cursor, page_number) => readRows<QualityMaterial>('/materials/quality', {
  cursor, page_number,
}), [], 50, 'materials')
const keyword = ref('')
const visibleRows = computed(() => localFilter(
  page.rows.value.map(row => ({ ...row, plan_no: row.plan_nos.join('、') })), keyword.value,
  ['plan_no', 'product_code', 'version', 'edition', 'item_code', 'item_name']))
</script>

<template>
  <PagedTableCard :page="page" title="待入库物料" v-model:search="keyword" search-placeholder="本页搜计划号、厂编或物料">
    <ResizableTable width-key="quality.materials" :data="visibleRows" v-loading="page.loading.value" row-key="id"
      :empty-text="keyword.trim() ? '本页无匹配物料' : '暂无待入库物料'">
      <ElTableColumn prop="plan_no" label="计划号" min-width="150">
        <template #default="{ row }">
          <div v-for="no in row.plan_nos" :key="no">
            {{ no }} <ElTag v-if="row.frozen_plan_nos?.includes(no)" type="primary" size="small">已冻结</ElTag>
          </div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="175">
        <template #default="{ row }"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="180">
        <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
      </ElTableColumn>
      <ElTableColumn label="质量" width="100">
        <template #default="{ row }">
          <ElTag size="small" :type="row.result_type === 'passed' ? 'success' : 'danger'">{{ qualityStatus[row.result_type] }}</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" class-name="data-metric" label="数量（件）" width="120" align="right" />
      <ElTableColumn label="操作" fixed="right" width="105" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <ElButton v-if="can(row.result_type === 'passed' ? 'qc:good-in' : 'qc:scrap-issue')"
            link type="primary" :disabled="page.loading.value" @click="selected = row">{{ qualityStatus[row.result_type] }}入库</ElButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <QualityInboundDialog v-if="selected" :row="selected" @close="selected = undefined" @saved="page.refresh()" />
</template>
