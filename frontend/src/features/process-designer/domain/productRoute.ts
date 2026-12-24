import type { ProductionOperation } from '@/features/production-departments'
import { outsourceNodeLabel, outsourceProcessOf } from '@/shared/outsourcing/processes'
import { PROCESS_FLOW_SCHEMA_VERSION, type FlowNode, type InspectionType } from '@/shared/process-flow/types'
import type { ProcessFlow, ProductEditionDetail, ProductRoute, RouteNode } from './types'

export const inspectionCodes: Record<InspectionType, string> = {
  IQC: 'OP-QC-IQC', IPQC: 'OP-QC-IPQC', FQC: 'OP-QC-FQC', OQC: 'OP-QC-OQC', 线检: 'OP-QC-LINE',
}
const inspectionTypes = new Map(Object.entries(inspectionCodes).map(([type, code]) => [code, type as InspectionType]))
const specialNodes = new Map([
  ['OP-OUTSOURCE', 'outsource'], ['OP-WAREHOUSE', 'warehouse'], ['OP-FINISHED', 'finished'],
])
const operationCodes = new Map([...specialNodes].map(([code, kind]) => [kind, code]))
const operationLabels: Record<string, string> = {
  'OP-ST': '冲压', 'OP-NC': 'NC', 'OP-DRILL': '钻床', 'OP-CNC': 'CNC', 'OP-GRINDING': '打磨',
  'OP-VIBRATION': '振机', 'OP-LASER': '焊接', 'OP-ASSEMBLY': '装配', 'OP-BUY': '外购入库',
  'OP-OUTSOURCE': '外发', 'OP-WAREHOUSE': '入库', 'OP-FINISHED': '成品入库',
}

export function operationName(code: string) {
  return inspectionTypes.get(code) ?? operationLabels[code] ?? '其他工序'
}

const paletteKeys = new Map([
  ['OP-ST', '1'], ['OP-CNC', '2'], ['OP-NC', '3'], ['OP-DRILL', '4'], ['OP-GRINDING', '5'],
  ['OP-VIBRATION', '6'], ['outsource', '7'], ['OP-BUY', '8'], ['OP-ASSEMBLY', '9'], ['OP-LASER', '0'],
  ['qc', 'Q'], ['warehouse', 'A'], ['finished', 'X'],
])

export function departmentShortcutKey(department: ProductionOperation) {
  return paletteKeys.get(department.code)
}

// 画布将五种检验合为一个工具，保存时由所选检验类型恢复实际工序节点编号。
export function operationPalette(nodes: ProductionOperation[]): ProductionOperation[] {
  const palette = new Map<string, ProductionOperation>()
  for (const node of nodes) {
    const code = inspectionTypes.has(node.code) ? 'qc' : specialNodes.get(node.code) ?? node.code
    palette.set(code, { ...node, code, name: code === 'qc' ? 'QC' : node.name })
  }
  const ordered: ProductionOperation[] = []
  for (const code of paletteKeys.keys()) {
    const node = palette.get(code)
    if (node) ordered.push(node)
  }
  return ordered.concat([...palette.values()].filter(node => !paletteKeys.has(node.code)))
}

function canvasNode(node: RouteNode, names: Map<string, string>): FlowNode {
  const { code: id, x, y, display } = node
  const base = {
    id, x, y, label_position: display.label_position ?? undefined,
    z_index: display.z_index ?? undefined, rotation: display.rotation ?? undefined,
  }
  if (node.node_kind === 'part') {
    if (!node.part_code || !names.has(node.part_code)) throw new Error(`流程节点 ${id} 引用的配件不在 BOM 中`)
    return { ...base, type: 'part', part_code: node.part_code, label: display.label ?? names.get(node.part_code)! }
  }
  if (node.node_kind === 'pending_qc') {
    return { ...base, type: 'department', department_code: 'qc', label: display.label ?? 'QC' }
  }
  const code = node.operation_node_code
  if (!code) throw new Error(`流程节点 ${id} 缺少工序编号`)
  const inspection = inspectionTypes.get(code)
  return {
    ...base, type: 'department', department_code: inspection ? 'qc' : specialNodes.get(code) ?? code,
    inspection_type: inspection,
    label: node.outsource_process ? outsourceNodeLabel(node.outsource_process)
      : display.label ?? inspection ?? operationLabels[code] ?? code,
  }
}

export function toCanvas(product: ProductEditionDetail): ProcessFlow {
  const names = new Map(product.bom_items.map(item => [item.part_code, item.part_name]))
  return {
    schema_version: PROCESS_FLOW_SCHEMA_VERSION,
    nodes: product.route.nodes.map(node => canvasNode(node, names)),
    edges: product.route.edges.map(({ code, source_node_code, target_node_code, display }) => ({
      id: code, edge_type: 'polyline', source_node_id: source_node_code, target_node_id: target_node_code,
      source_anchor_id: display.source_anchor_id ?? undefined, target_anchor_id: display.target_anchor_id ?? undefined,
      start_point: display.start_point ?? undefined, end_point: display.end_point ?? undefined,
      points: display.points ?? undefined, label: display.label ?? undefined,
      label_position: display.label_position ?? undefined, z_index: display.z_index ?? undefined,
    })),
  }
}

function routeNode(node: FlowNode, original?: RouteNode): RouteNode {
  const { id: code, x, y, label, label_position, z_index, rotation } = node
  const base = { code, x, y, display: { label, label_position, z_index, rotation } }
  if (node.type === 'part') return { ...base, node_kind: 'part', part_code: node.part_code }
  const kind = node.department_code
  if (kind === 'qc' && !node.inspection_type) return { ...base, node_kind: 'pending_qc' }
  const operation = kind === 'qc' && node.inspection_type ? inspectionCodes[node.inspection_type]
    : operationCodes.get(kind) ?? kind
  const outsource = kind === 'outsource' ? outsourceProcessOf(label) : undefined
  if (outsource && original?.outsource_process === outsource && original.display.label) {
    base.display.label = original.display.label
  }
  return {
    ...base, node_kind: 'operation', operation_node_code: operation, outsource_process: outsource,
    assembly_code: original?.operation_node_code === operation ? original.assembly_code : undefined,
  }
}

export function toProductRoute(flow: ProcessFlow, original: ProductRoute): ProductRoute {
  const nodes = new Map(original.nodes.map(node => [node.code, node]))
  return {
    nodes: flow.nodes.map(node => routeNode(node, nodes.get(node.id))),
    edges: flow.edges.map(({ id, edge_type, source_node_id, target_node_id, ...display }) => ({
      code: id, source_node_code: source_node_id, target_node_code: target_node_id, display,
    })),
  }
}
