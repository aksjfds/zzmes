<script setup lang="ts">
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
}), [])
const keyword = ref('')
const visibleRows = computed(() => localFilter(
  page.rows.value.map(row => ({ ...row, plan_no: row.plan_nos.join('、') })), keyword.value,
  ['plan_no', 'product_code', 'item_code', 'item_name']))
</script>

<template>
  <PagedTableCard :page="page" title="待入库物料" v-model:search="keyword" search-placeholder="本页搜计划号、厂编或物料">
    <ElTable :data="visibleRows" v-loading="page.loading.value" row-key="id"
      :empty-text="keyword.trim() ? '本页无匹配物料' : '暂无待入库物料'">
      <ElTableColumn prop="plan_no" label="计划号" min-width="145" />
      <ElTableColumn label="厂编 / 版本 / 版号" min-width="175">
        <template #default="{ row }">{{ row.product_code }} / {{ row.version }} / {{ row.edition }}</template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="180">
        <template #default="{ row }">{{ row.item_code }} · {{ row.item_name }}</template>
      </ElTableColumn>
      <ElTableColumn label="质量" width="100">
        <template #default="{ row }">
          <ElTag size="small" :type="row.result_type === 'passed' ? 'success' : 'danger'">{{ qualityStatus[row.result_type] }}</ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="quantity" label="数量（件）" width="120" align="right" />
      <ElTableColumn label="操作" fixed="right" width="105">
        <template #default="{ row }">
          <ElButton v-if="can(row.result_type === 'passed' ? 'qc:good-issue' : 'qc:scrap-issue')"
            link type="primary" :disabled="page.loading.value" @click="selected = row">{{ qualityStatus[row.result_type] }}入库</ElButton>
          <span v-else>—</span>
        </template>
      </ElTableColumn>
    </ElTable>
  </PagedTableCard>
  <QualityInboundDialog v-if="selected" :row="selected" @close="selected = undefined" @saved="page.refresh()" />
</template>
