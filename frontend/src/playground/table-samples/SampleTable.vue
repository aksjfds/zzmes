<script setup lang="ts">
import { computed } from 'vue'
import { useCompactViewport } from '@/shared/layout/useCompactViewport'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import SampleCell from './SampleCell.vue'
import DialogTable from '@/shared/dialog/DialogTable.vue'
import type { Cell, Sample, SampleRow } from './sample'

const props = defineProps<{ sample: Sample; rows: SampleRow[] }>()
const compact = useCompactViewport()
const expandable = computed(() => props.sample.rows.some(row => row.detail))
const actions = new Set(['操作', '来源', '追溯', '来源行', '产出行'])
const widths: Record<string, number> = {
  '操作内容': 175,
  '生产计划': 245, '已发货 / 订单数': 160, '已入库 / 计划数': 165,
  '厂编': 165, '客户 / 客编': 190,
  '上游 / 下游': 145, '排产日期': 220,
  '已交货 / 订单数': 160, '完成数 / 计划数': 148, '完成数 / 任务量': 148,
  '物料': 155, '计划号': 145, '客户单号': 145, '单据': 170, '状态': 110, '工艺路线': 168,
  '流向': 190, '已加工': 150, '质检结果': 170, '组成配件及用量': 240, '检验人 / 派检单': 145,
}

const progressWidths: Record<string, number> = {
  '计划号': 125, '客户 / 客户单号': 145, '厂编': 130, '物料': 130, '工序': 80, '订单交期': 115, '交料日期': 115,
}

function columnWidth(label: string, cells: Cell[]) {
  if (props.sample.key === '工序明细') return label.length > 2 ? 90 : 72
  if (['生产进度总表', '部门生产进度'].includes(props.sample.key) && progressWidths[label]) return progressWidths[label]
  if (label === '单选') return 50
  if (actions.has(label)) return Math.max(90, ...cells.map(cell => String(cell).length * 16 + 32))
  if (widths[label]) return widths[label]
  if (label.endsWith('时间')) return 170
  if (label.endsWith('日期')) return 125
  const lengths = cells.flat().map(value => String(value).replace(/[^\x00-\x7F]/g, 'xx').length)
  return Math.max(95, label.length * 16 + 36, Math.min(225, Math.max(...lengths) * 8 + 36))
}

const columns = computed(() => props.sample.columns.map((label, index) => {
  const cells = props.sample.rows.map(row => row.cells[index]!)
  const numeric = label === '订单数' || cells.every(value => typeof value === 'number') || /数 \/|实收 \/|入库 \/|交货 \/|发货 \/|库存 \/|单价/.test(label)
  const buttons = actions.has(label)
  const width = columnWidth(label, cells)
  return { label, index, numeric, buttons, width }
}))
</script>

<template>
  <component :is="sample.dialog ? DialogTable : ResizableTable"
    v-bind="sample.dialog ? { rows } : { data: rows, widthKey: 'test.' + sample.key }"
    :row-expandable="(row: SampleRow) => !!row.detail" empty-text="无匹配记录">
    <ElTableColumn v-if="expandable" type="expand" width="46">
      <template #default="{ row }">
        <div v-if="row.detail" class="detail">
          <SampleTable :sample="row.detail" :rows="row.detail.rows" />
        </div>
      </template>
    </ElTableColumn>
    <ElTableColumn v-for="col in columns" :key="col.label" :label="col.label === '单选' ? '' : col.label"
      :min-width="col.width" :align="col.numeric ? 'right' : ['已加工', '已加工工序', '已加工工艺', '生产计划', '状态', '质量'].includes(col.label) ? 'center' : 'left'"
      :class-name="col.buttons ? 'table-actions' : col.numeric ? 'data-metric' : ''"
      :fixed="!compact && col.label === '操作' ? 'right' : false" :show-overflow-tooltip="false">
      <template #default="{ row }">
        <SampleCell :value="row.cells[col.index]" :label="col.label" :buttons="col.buttons" />
      </template>
    </ElTableColumn>
  </component>
</template>

<style scoped>
.detail { padding: 12px 20px; }
</style>
