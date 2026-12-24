import { formatFactoryCode, hasProductEdition } from '@/shared/format/factoryCode'
import type { Field, PrintSheet } from '@/shared/printing/sheet'
import type { MaterialDocument } from './api/materials'
import { kindLabels } from './materialStatus'

type PreviewLine = {
  inspection_no?: string | null; next_step?: string | null
  product_code?: string | null; version?: string | null; edition?: string | null
  item_code?: string | null; item_name?: string | null; plan_no?: string | null
  quantity: number; source?: string | null; destination?: string | null; result?: string | null
}

// 预览只读取当前表单，不生成业务单号、二维码或记账请求。
export function handoffPreview(kind: MaterialDocument['document_type'], lines: PreviewLine[], extra: Field[] = []): PrintSheet {
  const fields: Field[] = []
  const columns: string[] = []
  const rows = lines.map(() => [] as (string | number)[])
  function column(label: string, values: (string | null | undefined)[], shared = false) {
    if (!values.some(Boolean)) return
    if (shared && values[0] && new Set(values).size === 1) {
      fields.push([label, values[0]])
      return
    }
    columns.push(label)
    rows.forEach((row, i) => row.push(values[i] || '—'))
  }
  column('发出', lines.map(line => line.source), true)
  const mixed = new Set(lines.map(line => line.next_step)).size > 1
  column('接收', lines.map(line => mixed ? line.destination : [line.destination, line.next_step].filter(Boolean).join(' · ')), true)
  if (mixed) column('下一步', lines.map(line => line.next_step))
  column('计划号', lines.map(line => line.plan_no), true)
  if (kind === 'warehouse_in' || kind === 'scrap_in') column('送检单', lines.map(line => line.inspection_no), true)
  column('质检结果', lines.map(line => line.result))
  column('厂编', lines.map(line => hasProductEdition(line) ? formatFactoryCode(line) : line.product_code))
  column('物料编码', lines.map(line => line.item_code))
  column('名称', lines.map(line => line.item_name))
  columns.push('发出数量', '实收数量', '遗失数量')
  rows.forEach((row, i) => row.push(lines[i]!.quantity, '', ''))
  return {
    title: kindLabels[kind] + '单', no: '', createdAt: new Date().toISOString(),
    fields: [...fields, ...extra], columns, rows, signatures: ['开单人', '发出人', '接收人'],
  }
}
