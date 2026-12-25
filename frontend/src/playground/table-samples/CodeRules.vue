<script setup lang="ts">
import { computed, ref } from 'vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'

const search = ref('')

function documentRule(name: string, prefix: string, sequence: number, note: string) {
  return { name, format: prefix + '-L-序号', example: prefix + '-L-' + sequence, note }
}

// 示例按正式业务生成器编写，不使用打印样张里的 TEST 占位单号。
const rules = [
  { name: '操作流水号', format: 'L-序号', example: 'L-1024', note: '全系统共用递增序号，不补零，可跳号。' },
  documentRule('派工单号', 'A', 1024, '确认派工时生成。'),
  documentRule('委外单号', 'A', 1041, '委外部派工时生成，与派工单共用前缀。'),
  documentRule('返修单号', 'R', 1031, '返修派工时生成。'),
  documentRule('加工记录号', 'P', 1025, '派工或返修首次生成加工记录时分配。'),
  documentRule('送检单号', 'I', 1026, '过程送检、主流程送检、复检和冻结转仓共用。'),
  documentRule('派检单号', 'Q', 1028, '品质部派检时生成。'),
  documentRule('检验结果单号', 'Z', 1029, '自检录入和品质部判定共用。'),
  documentRule('回料单号', 'RETURN', 1030, '合格件与返修件同单回料时共用一个单号。'),
  documentRule('领料申请单号', 'MR', 1032, '提交申请时生成。'),
  documentRule('仓库发料单号', 'PICK', 1033, '仓库确认发出时生成，独立于领料申请单号。'),
  documentRule('移料单号', 'MOVE', 1035, '工序间移料时生成。'),
  documentRule('合格入库单号', 'IN', 1037, '合格物料发往仓库时生成。'),
  documentRule('报废入库单号', 'SCRAP', 1038, '报废物料发往报废仓时生成。'),
  documentRule('采购记录号', 'PO', 1039, '新建外购采购记录时生成，分批收货沿用原号。'),
  documentRule('销售出库单号', 'S', 1040, '业务部确认开单时生成，仓库确认出库沿用原号。'),
  { name: '生产计划号', format: 'P-8位随机码', example: 'P-3D6DA772', note: '计划号留空时生成，随机码由 0–9 和 A–F 组成。' },
  { name: '补料计划号', format: 'P-8位随机码', example: 'P-A3685B21', note: '留空时按生产计划规则生成，不拼接原计划号。' },
  { name: '备料计划号', format: 'B-8位随机码', example: 'B-57E31C09', note: '计划号留空时生成，随机码由 0–9 和 A–F 组成。' },
  { name: '配件厂编', format: '厂编-序号', example: 'Z8739-01', note: '当前 BOM 中同厂编的最大数字后缀加 1，从 01 开始，至少两位。' },
  { name: '装配体厂编', format: '厂编-序号', example: 'Z8739-81', note: '没有可复用的装配体编号时，从 81 起跳过已占用的编号。' },
]

const rows = computed(() => {
  const term = search.value.trim().toUpperCase()
  return rules.filter(row => [row.name, row.format, row.example, row.note].some(value => value.toUpperCase().includes(term)))
})
</script>

<template>
  <main>
    <DataTableCard v-model:search="search" search-placeholder="名称 / 编码">
      <template #title>编码规则</template>
      <template #summary><span class="erp-muted">单号中的 L-序号取自开单流水。</span></template>
      <ResizableTable width-key="test.code-rules" :data="rows" stripe row-key="name" empty-text="未找到匹配的编码">
        <ElTableColumn prop="name" label="名称" min-width="150" />
        <ElTableColumn prop="format" label="编码格式" min-width="165" />
        <ElTableColumn prop="example" label="示例" class-name="data-reference" min-width="175" />
        <ElTableColumn prop="note" label="说明" min-width="320" align="left" />
      </ResizableTable>
    </DataTableCard>
  </main>
</template>
