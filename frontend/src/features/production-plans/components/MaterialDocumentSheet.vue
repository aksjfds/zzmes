<script setup lang="ts">
import { computed } from 'vue'
import { departmentNames } from '@/features/production-departments'
import { operationName } from '@/features/process-designer'
import ProductionDocumentSheet from '@/shared/printing/ProductionDocumentSheet.vue'
import type { MaterialDocument } from '../api/materials'
import { kindLabels } from '../materialStatus'

const props = defineProps<{
  document: MaterialDocument
  mode?: 'send' | 'receive' | 'cancel'
}>()
const quantities = defineModel<(number | undefined)[]>('quantities', { default: () => [] })
const note = defineModel<string>('note', { default: '' })
const title = computed(() => kindLabels[props.document.document_type] + '单'
  + (props.document.state === 'cancelled' ? '（已取消）' : ''))

const items = computed(() => {
  const row = props.document
  const from = departmentNames[row.from_department_code]
  const to = departmentNames[row.to_department_code]
  return row.lines.map((line, index) => {
    const origin = row.from_department_code === 'qc' && line.result_qc ? line.result_qc : line.source_operation
    const target = row.qc_node_code || line.target_operation
    const source = line.source_bin || (origin && operationName(origin))
    const destination = line.target_bin || (target && operationName(target))
    const route = [from, source].filter(Boolean).join(' · ') + ' → ' + [to, destination].filter(Boolean).join(' · ')
    const received = props.mode === 'receive' ? quantities.value[index] : line.received_quantity
    return {
      line, route, received,
      product: [line.product_code, line.product_name].filter(Boolean).join(' · '),
      material: [line.item_code, line.item_name].filter(Boolean).join(' · '),
      lost: received != null && received >= 0 && received < line.quantity ? line.quantity - received : 0,
    }
  })
})

const fields = computed(() => {
  const row = props.document
  const values: [string, string | null, string?][] = []
  if (row.worker_name) values.push([[row.from_department_code, row.to_department_code].includes('outsource') ? '加工商' : '工人', row.worker_name])
  if (row.process_name) values.push(['工艺', row.process_name])
  if (row.inspection_type) values.push(['送检类型', row.inspection_type === 'main' ? '主流程 QC' : '过程 QC'])
  items.value.forEach((item, index) => {
    const suffix = items.value.length > 1 ? ' ' + (index + 1) : ''
    values.push(['产品' + suffix, item.product], ['物料' + suffix, item.material],
      ['交接' + suffix, null, 'handoff-' + index])
  })
  values.push(['备注', row.receipt_note, 'note'])
  return values
})
</script>

<template>
  <ProductionDocumentSheet :title="title" :number="document.no" :time="document.created_at"
    :fields="fields">
    <template v-for="(item, index) in items" :key="item.line.line_no" #[`handoff-${index}`]>
      <div class="receipt-quantity">
        <span>{{ item.route }}，出料 {{ item.line.quantity }}</span>
        <template v-if="mode === 'receive'">
          <label :for="'receipt-' + item.line.line_no">实收</label>
          <ElInputNumber v-model="quantities[index]" :id="'receipt-' + item.line.line_no"
            :min="0" :max="item.line.quantity" :precision="0" :aria-label="item.material + '实收数量'" />
        </template>
        <span v-else-if="item.received != null">实收 {{ item.received }}</span>
        <ElText v-if="item.lost" type="danger">遗失 {{ item.lost }}</ElText>
      </div>
    </template>
    <template #note>
      <ElInput v-if="mode === 'receive' || mode === 'cancel'" v-model="note" type="textarea" :rows="3"
        :maxlength="mode === 'cancel' ? 500 : 1000" show-word-limit
        :aria-label="mode === 'cancel' ? '取消原因' : '接收备注'"
        :placeholder="mode === 'cancel' ? '请输入取消原因（必填）' : items.some(item => item.lost) ? '少收须填写原因' : '接收备注'" />
      <template v-else>{{ document.receipt_note || '—' }}</template>
    </template>
  </ProductionDocumentSheet>
</template>

<style scoped>
.receipt-quantity { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; white-space: normal; }
.receipt-quantity :deep(.el-input-number) { width: 152px; }
</style>
