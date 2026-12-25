import type { OrderStatus } from '@/features/customer-orders'
import type { ProductEditionKey } from '@/features/process-designer'

export type PlanStatus = 'draft' | 'published' | 'cancelled' | 'completed'
export type PlanAction = 'publish' | 'withdraw' | 'complete' | 'cancel'
export type PlanKind = 'production' | 'stocking'
export type PlanItemInput = ProductEditionKey & { quantity: number } & (
  | { order_item_id: number; source_plan_item_id?: number | null }
  | { item_kind: 'finished' }
  | { item_kind: 'part'; part_code: string; first_node_code: string; entry_node_code: string | null; qc_node_code: string | null }
)
export type PlanItem = PlanItemInput & {
  id: number
  product_name: string | null
  part_name?: string | null
  first_due_date: string | null
  last_due_date: string | null
  completed_quantity: number
  frozen?: boolean
}

export type ProductionPlan = {
  kind: PlanKind
  no: string
  source_plan_no?: string | null
  has_supplements?: boolean
  order_no?: string
  order_status?: OrderStatus
  order_date?: string
  delivery_date?: string
  note: string
  revision: number
  status: PlanStatus
  created_at: string
  published_at: string | null
  completed_at: string | null
  cancelled_at: string | null
  items: PlanItem[]
}

export type PreparationOptions = {
  data: {
    first_node_code: string
    operation_node_code: string
    department_code: string
    entry_points: { entry_node_code: string; qc_node_code: string | null; operation_node_code: string }[]
  }[]
  qc_options: string[]
}

export type PlanLineDraft = {
  key: number
  design?: ProductEditionKey
  quantity?: number
  order_item_id?: number
  item_kind: 'finished' | 'part'
  part_code?: string
  first_node_code?: string
  entry_node_code?: string
  qc_node_code?: string
}
