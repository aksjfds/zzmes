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
  components: { kind: 'part' | 'assembly'; item_code: string; usage_quantity: number }[]
}

export type AssemblyBomLabelUpdate = {
  assembly_code: string
  new_assembly_code?: string
  assembly_name?: string
}

export type ProductEditionKey = { product_code: string; version: string; edition: string }
export type ProductEdition = ProductEditionKey & { state: 'draft' | 'published' }
export type CustomerMapping = { customer_code: string; customer_product_code: string }

export type ProductChoice = CustomerMapping & { product_code: string; product_name: string; version: string }

export type ProductSummary = ProductEdition & {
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

export type CreateProductPayload = ProductEditionKey & {
  product_name: string
  customer_codes: CustomerMapping[]
  bom_items: BomItem[]
}

export type ProductEditionDetail = ProductSummary & {
  draft_error?: string | null
  bom_items: BomItem[]
  assembly_bom_items: AssemblyBomItem[]
  route: ProductRoute
}

export function productEditionKey({ product_code, version, edition }: ProductEditionKey) {
  return JSON.stringify([product_code, version, edition])
}

export const productVersionStatusLabels = { draft: '草稿', published: '已发布' } as const
