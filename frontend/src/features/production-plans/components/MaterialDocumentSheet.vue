<script setup lang="ts">
import { assignmentLabel } from '../api/operations'
import { computed } from 'vue'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { departmentNames } from '@/features/production-departments'
import { operationName } from '@/features/process-designer'
import ProductionDocumentSheet from '@/shared/printing/ProductionDocumentSheet.vue'
import { documentScanText } from '@/shared/printing/documentScanText'
import type { Field, PrintSheet } from '@/shared/printing/sheet'
import type { MaterialDocument } from '../api/materials'
import { kindLabels } from '../materialStatus'

const props = defineProps<{ document: MaterialDocument }>()

function location(department: string, bin: string | null, operation: string | null, process?: string | null) {
  return [departmentNames[department], bin || (operation && operationName(operation)), process].filter(Boolean).join(' · ')
}

const sheet = computed<PrintSheet>(() => {
  const doc = props.document
  const kind = doc.document_type
  const title = kindLabels[kind] + '单'
  const fields: Field[] = []
  const columns: string[] = []
  const rows: string[][] = doc.lines.map(() => [])
  // 不同明细的去向或单号不同时，逐行列出，避免把首行信息套给整单。
  function dimension(label: string, values: (string | null)[]) {
    if (!values.some(Boolean)) return
    if (new Set(values).size === 1) fields.push([label, values[0]!])
    else {
      columns.push(label)
      rows.forEach((row, index) => row.push(values[index] || '—'))
    }
  }
  dimension('发出', doc.lines.map(line => location(doc.from_department_code, line.source_bin,
    doc.from_department_code === 'qc' && line.result_qc ? line.result_qc : line.source_operation)))
  const steps = doc.lines.map(line => line.next_step ?? null)
  const splitSteps = kind === 'return_transfer' && new Set(steps).size > 1
  dimension('接收', doc.lines.map(line => location(doc.to_department_code, line.target_bin,
    doc.qc_node_code || line.target_operation, kind === 'return_transfer' && !splitSteps ? line.next_step : null)))
  if (splitSteps) dimension('下一步', steps)
  dimension('计划号', doc.lines.map(line => line.plan_no))
  if (kind === 'inspection' && doc.inspection_type === 'freeze') fields.push(['用途', '冻结转仓'])
  if (doc.request_no) fields.push(['领料申请单', doc.request_no])
  if (doc.assignment_no) fields.push([assignmentLabel(doc.from_department_code), doc.assignment_no])
  if (doc.process_name && kind !== 'return_transfer') fields.push(['工艺', doc.process_name])
  if (doc.worker_name) fields.push([doc.from_department_code === 'outsource' ? '加工商' : '工人', doc.worker_name])
  if (kind === 'operation_transfer' && doc.receiver_name) fields.push(['接收人', doc.receiver_name])
  if (kind === 'warehouse_in') dimension('送检单', doc.lines.map(line => line.inspection_no))
  else dimension('检验结果单', doc.lines.map(line => line.inspection_result_no))
  if (kind === 'return_transfer') {
    columns.push('质检结果')
    rows.forEach((row, index) => row.push(doc.lines[index]!.result_type === 'repair' ? '返修' : '合格'))
  }
  return {
    no: doc.no, title: title + (doc.state === 'cancelled' ? '（已取消）' : ''),
    createdAt: doc.created_at, qr: documentScanText(doc.no), fields,
    columns: [...columns, '厂编', '物料编码', '名称', '发出数量', '实收数量', '遗失数量'],
    rows: doc.lines.map((line, index) => [
      ...rows[index]!, formatFactoryCode(line), line.item_code, line.item_name || '—', line.quantity,
      line.received_quantity ?? '', line.received_quantity == null ? '' : line.quantity - line.received_quantity,
    ]),
    signatures: ['开单人', '发出人', '接收人'], note: doc.receipt_note || '',
  }
})
</script>

<template>
  <ProductionDocumentSheet :sheet="sheet">
    <template v-if="$slots.received" #cell="{ index, column, value }">
      <slot v-if="column === sheet.columns.length - 2" name="received" :line="document.lines[index]!" :index="index" />
      <slot v-else-if="column === sheet.columns.length - 1" name="lost" :line="document.lines[index]!" :index="index" />
      <template v-else>{{ value }}</template>
    </template>
    <template v-if="$slots.note" #note><slot name="note" /></template>
  </ProductionDocumentSheet>
</template>
