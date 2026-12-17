export const PROCESS_FLOW_SCHEMA_VERSION = 8 as const
export type FlowNodeType = 'part' | 'department'
export type FlowPoint = { x: number; y: number }
export const inspectionTypes = ['IQC', 'IPQC', 'FQC', 'OQC', '线检'] as const
export type InspectionType = typeof inspectionTypes[number]

export function inspectionType(value: unknown): InspectionType | undefined {
  return inspectionTypes.find(type => type === value)
}
type FlowNodeBase = FlowPoint & {
  id: string
  label: string
  label_position?: FlowPoint
  z_index?: number
  rotation?: number
}
export type FlowNode = FlowNodeBase & (
  | { type: 'part'; part_code: string }
  | { type: 'department'; department_code: string; inspection_type?: InspectionType }
)
export type FlowEdge = {
  id: string
  edge_type: 'polyline'
  source_node_id: string
  target_node_id: string
  source_anchor_id?: string
  target_anchor_id?: string
  start_point?: FlowPoint
  end_point?: FlowPoint
  points?: FlowPoint[]
  label?: string
  label_position?: FlowPoint
  z_index?: number
}
export type ProcessFlow = {
  schema_version: typeof PROCESS_FLOW_SCHEMA_VERSION
  nodes: FlowNode[]
  edges: FlowEdge[]
}
