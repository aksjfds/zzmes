import type { TableQuery } from '@/shared/table/useTableTimeSort'
import { service } from '@/api/request'

type OrderItemInput = { customer_product_code: string; quantity: number; note: string }
export type OrderProduct = OrderItemInput & { id: number; delivered_quantity: number }
export type OrderInput = {
  customer_code: string
  no: string
  upstream_no: string | null
  order_date: string
  delivery_date: string
  note: string
  items: OrderItemInput[]
}
export const orderStatusLabels = {
  draft: '草稿', published: '已发布', cancelled: '取消', completed: '已完成', closed: '已结单',
} as const
export type OrderStatus = keyof typeof orderStatusLabels

export type CustomerOrder = Omit<OrderInput, 'items'> & {
  customer_name: string
  status: OrderStatus
  closed_at: string | null
  revision: number
  created_at: string
  items: OrderProduct[]
}
export type OrderFilters = TableQuery & { status?: OrderStatus; order_no?: string }

export async function queryOrders(page: number, filters: OrderFilters) {
  const response = await service.get<{ data: CustomerOrder[]; total: number | null }>('/customer-orders', {
    params: { ...filters, page, page_size: 50, include_total: true },
  })
  const { data, total } = response.data
  if (total == null) throw new Error('未返回订单总数')
  return { data, total }
}

export async function getOrder(order_no: string) {
  return (await service.get<{ data: CustomerOrder }>('/customer-orders/detail', { dialogLookup: true, params: { order_no } })).data.data
}

export async function createOrder(input: OrderInput) {
  return (await service.post<{ data: CustomerOrder }>('/customer-orders', input)).data.data
}

export async function updateDraft(input: OrderInput, expected_revision: number) {
  return (await service.put<{ data: CustomerOrder }>('/customer-orders', { ...input, expected_revision })).data.data
}

export type OrderAction = 'publish' | 'cancel' | 'close'

export async function changeOrderStatus(order: CustomerOrder, action: OrderAction) {
  return (await service.post<{ data: CustomerOrder }>(`/customer-orders/${action}`,
    { expected_revision: order.revision }, { params: { order_no: order.no } })).data.data
}
