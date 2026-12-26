import type { OrderStatus } from '@/features/orders'
import { service } from '@/shared/api/request'
import type { PlanKind, ProductionPlan } from './types'
import type { Task } from '@/features/execution'

export type ProgressTask = Pick<Task, 'id' | 'node_code' | 'operation_node_code' | 'department_code' | 'item_code'
  | 'item_name' | 'task_quantity' | 'due_date' | 'process_set_id' | 'metrics' | 'material_flows'> & {
  entries: { code: string; finished: boolean; downstream_task_ids: number[] }[]
  downstream_task_ids: number[]
  preparation_qc_node_code: string | null
}

export type ProgressItem = {
  id: number
  product_code: string
  finishing_code: string
  version: string
  quantity: number
  completed_quantity: number
  frozen: boolean
  item_kind: 'finished' | 'part'
  part_code: string | null
  tasks: ProgressTask[]
  warehouse_receipts: {
    source_task_id: number
    qc_task_id: number | null
    entry_point_code: string
    warehouse_code: string
    source_item_code: string
    target_item_code: string
    quantity: number
  }[]
}

export type ProgressPlan = Pick<ProductionPlan, 'no' | 'kind' | 'note' | 'revision' | 'source_plan_no'> & {
  order_no: string | null
  status: 'published' | 'completed'
  items: ProgressItem[]
}

type ProgressQuantities = {
  plan_nos: string[]
  planned_quantity: number
  completed_quantity: number
}

export type ProgressOrder = ProgressQuantities & {
  order_no: string
  customer_code: string
  customer_name: string
  order_date: string
  delivery_date: string
  status: OrderStatus
  closed_at: string | null
  plan_count: number
  lines: (ProgressQuantities & {
    plan_quantities: Record<string, number>
    source_plan_nos: Record<string, string>
    order_line_no: number
    customer_product_code: string
    quantity: number
    delivered_quantity: number
  })[]
}

export type BoardItem = Pick<ProgressItem, 'id' | 'product_code' | 'finishing_code' | 'version' | 'quantity' | 'completed_quantity' | 'frozen'> & {
  product_name: string
  order_quantity: number
  materials: { item_code: string; item_name: string }[]
}
export type BoardPlan = Pick<ProgressPlan, 'no' | 'status' | 'revision' | 'source_plan_no' | 'order_no'> & { customer_name: string; items: BoardItem[] }

export async function queryBoard(params: { page: number; before_no?: string; plan_no?: string; order_no?: string }, dialogSignal?: AbortSignal) {
  return (await service.get<{ data: BoardPlan[]; total: number }>('/production-progress/board', {
    params, signal: dialogSignal, dialogLookup: !!dialogSignal,
  })).data
}

type ProgressPage<T> = { data: T[]; total?: number | null; next_before_no: string | null }
export type ProgressFilter = { page_number?: number; item_id?: number; order_no?: string; plan_no?: string; status?: ProgressPlan['status'] }

export async function queryProductionProgress(plan_type: PlanKind, filters: ProgressFilter, before_no?: string, signal?: AbortSignal) {
  const params = { ...filters, plan_type, before_no, order_no: plan_type === 'production' ? filters.order_no : undefined }
  return (await service.get<ProgressPage<ProgressPlan>>('/production-progress', { params, signal })).data
}

export async function queryOrderProgress(order_no?: string, before_no?: string, page_number?: number) {
  const params = { order_no, before_no, page_number }
  return (await service.get<ProgressPage<ProgressOrder>>('/production-progress/orders', { params })).data
}
