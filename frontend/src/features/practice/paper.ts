import type { PrintSheet } from '@/shared/printing/sheet'
import { handoffPreview } from '@/features/production-plans'
import type { Lesson } from './model'

export function documentFor(lesson: Lesson): PrintSheet | undefined {
  const p = lesson.paper
  if (!p) return
  const no = lesson.incoming ? String(lesson.record.单号 ?? lesson.record.出库单号) : ''
  if (p.kind === 'sale') return {
    title: '销售出库单', createdAt: new Date().toISOString(), no, fields: [['客户',p.to],['订单号','SO-001']],
    columns: ['客编','数量'], rows: [['CL-01',p.count]], signatures: ['制单','收货'], total: p.count,
  }
  const base = { source: p.from, destination: p.to, product_code: 'Z8739', version: 'B', edition: '01',
    item_code: 'Z8739-01', item_name: '主体', plan_no: 'P-001' }
  const lines = p.repair ? [
    { ...base, quantity: p.count - p.repair, result: '合格' },
    { ...base, quantity: p.repair, result: '返修' },
  ].filter(row => row.quantity) : [{ ...base, quantity: p.count }]
  return { ...handoffPreview(p.kind, lines, lesson.action === '冻结转仓' ? [['用途','冻结转仓']] : []), no }
}
