import type { PrintSheet } from '@/shared/printing/sheet'
import type { deliveryNote } from '../api/salesDispatch'

export function deliverySheet(note: ReturnType<typeof deliveryNote>): PrintSheet {
  return {
    title: '送货单', no: note.no, createdAt: note.createdAt,
    fields: [['客户', note.customer], ['客户单号', note.orderNo]],
    columns: ['订单行', '客编', '送货数量'],
    rows: note.items.map(item => [item.lineNo, item.code, item.quantity]),
    total: note.items.reduce((sum, item) => sum + item.quantity, 0),
    signatures: ['收货人签字', '签收日期'],
  }
}
