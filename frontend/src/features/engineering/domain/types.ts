import type { FlowPoint } from '@/shared/process-flow/types'
import type { OutsourceProcess } from '@/shared/outsourcing/processes'
export type { FlowNodeType, FlowPoint, FlowNode, FlowEdge, ProcessFlow } from '@/shared/process-flow/types'

export type BomItem = {
  part_code: string
  part_name: string
  usage_quantity: number
  remark: string | null
}

export type AssemblyBomItem = {
  assembly_code: string
  assembly_name: string
  remark: string | null
  components: { kind: 'part' | 'assembly'; item_code: string; usage_quantity: number }[]
}

export type AssemblyBomLabelUpdate = {
  assembly_code: string
  new_assembly_code?: string
  assembly_name?: string
  remark?: string | null
}

export type ProductFinishing = { finishing_code: string; finishing_name: string }
export type ProductVersionKey = { product_code: string; finishing_code: string; version: string }
export type ProductVersion = ProductVersionKey & { finishing_name: string; state: 'draft' | 'published' }
export type CustomerMapping = { customer_code: string; customer_product_code: string }

export type ProductChoice = CustomerMapping & { product_code: string; product_name: string; finishing_code: string; finishing_name: string }

export type ProductSummary = ProductVersion & {
  product_name: string
  revision: number
  customer_codes: CustomerMapping[]
  created_at: string
  updated_at: string
}

type Display = {
  label?: string | null
  label_position?: FlowPoint | null
  z_index?: number | null
}

export type RouteNode = FlowPoint & {
  code: string
  node_kind: 'part' | 'operation' | 'pending_qc'
  part_code?: string | null
  operation_node_code?: string | null
  assembly_code?: string | null
  outsource_process?: OutsourceProcess | null
  display: Display & { rotation?: number | null }
}

export type ProductRoute = {
  nodes: RouteNode[]
  edges: {
    code: string
    source_node_code: string
    target_node_code: string
    display: Display & {
      source_anchor_id?: string | null
      target_anchor_id?: string | null
      start_point?: FlowPoint | null
      end_point?: FlowPoint | null
      points?: FlowPoint[] | null
    }
  }[]
}

export type CreateProductPayload = ProductVersionKey & {
  finishing_name: string
  product_name: string
  customer_codes: CustomerMapping[]
  bom_items: BomItem[]
}

export type ProductVersionDetail = ProductSummary & {
  draft_error?: string | null
  bom_items: BomItem[]
  assembly_bom_items: AssemblyBomItem[]
  route: ProductRoute
}

export function productVersionKey({ product_code, finishing_code, version }: ProductVersionKey) {
  return JSON.stringify([product_code, finishing_code, version])
}

export const productVersionStatusLabels = { draft: '草稿', published: '已发布' } as const
