import type { OrderStatus } from '@/features/customer-orders'
import type { DocumentData } from './operations'
import { readDialogRows, readRows, type WarehouseStock } from './materials'

export type SalesStock = WarehouseStock
export type ShipmentLine = {
  id: number
  line_no: number
  order_line_no: number
  customer_product_code: string
  warehouse_name: string
  order_item_id: number
  stock_in_warehouse_id: number
  product_code: string
  version: string
  edition: string
  quantity: number
}
export const shipmentStateLabels = { pending: '待出库', confirmed: '已出库' } as const

export type Shipment = {
  order_status: OrderStatus
  no: string
  order_no: string
  customer_code: string
  customer_name: string
  sender_name: string | null
  state: keyof typeof shipmentStateLabels
  created_at: string
  confirmed_at: string | null
  lines: ShipmentLine[]
}

export function queryShipments(order_no: string, state?: Shipment['state'], before_no?: string | number, page_number?: number) {
  return readRows<Shipment>('/sales-shipments', { order_no: order_no.trim() || undefined, state, before_no, page_number })
}

export function querySalesStocks(after_id?: string | number, page_number?: number, order_no?: string, order_item_id?: number, product_code?: string) {
  const query = order_item_id != null ? readDialogRows : readRows
  return query<SalesStock>('/sales-shipments/stock-options', { after_id, page_number, order_no, order_item_id, product_code, limit: 50 })
}

export function deliveryNote(document: DocumentData) {
  const { customer_name, order_no, created_at } = document.header
  const lines = document.sections.lines
  if (!lines?.length || typeof customer_name !== 'string' || typeof order_no !== 'string'
    || typeof created_at !== 'string') throw new Error('送货单信息不完整')

  const items = new Map<number, { lineNo: number; code: string; quantity: number }>()
  for (const { order_line_no, customer_product_code, quantity } of lines) {
    if (typeof order_line_no !== 'number' || typeof customer_product_code !== 'string'
      || typeof quantity !== 'number' || !Number.isSafeInteger(quantity) || quantity <= 0) {
      throw new Error('送货明细不完整')
    }
    const item = items.get(order_line_no)
    if (item) item.quantity += quantity
    else items.set(order_line_no, { lineNo: order_line_no, code: customer_product_code, quantity })
  }
  return {
    no: document.no, customer: customer_name, orderNo: order_no, createdAt: created_at,
    items: [...items.values()].sort((a, b) => a.lineNo - b.lineNo),
  }
}
