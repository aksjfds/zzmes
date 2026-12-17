import type LogicFlow from '@logicflow/core'
import { processFlowDisplayLabel, processFlowNodeAnchors, processFlowNodeSize } from './appearance'
import { processRouteNumbers } from './routeNumbers'
import { rebasePolylineEndpoints } from './routePolyline'
import {
  inspectionType,
  PROCESS_FLOW_SCHEMA_VERSION,
  type FlowEdge,
  type FlowNode,
  type FlowPoint,
  type ProcessFlow,
} from './types'

export function toLogicFlowData(
  flow: ProcessFlow,
  partNames: ReadonlyMap<string, string>,
): LogicFlow.GraphConfigData {
  const nodesById = nodeGeometryById(flow.nodes, partNames)
  const routeNumbers = processRouteNumbers(flow)
  return {
    nodes: flow.nodes.map((node) => ({
      id: node.id,
      type: node.type,
      x: node.x,
      y: node.y,
      text: node.label_position
        ? { value: node.label, ...node.label_position }
        : node.label,
      zIndex: node.z_index,
      rotate: node.rotation,
      properties: {
        routeNumber: routeNumbers.get(node.id) ?? null,
        ...(node.type === 'part'
          ? { partCode: node.part_code, partDisplayName: partNames.get(node.part_code) ?? null }
          : { departmentCode: node.department_code, inspectionType: node.inspection_type }),
      },
    })),
    edges: flow.edges.map(source => {
      const edge = normalizeEdgeAnchor(source, nodesById)
      return {
        id: edge.id,
        type: edge.edge_type,
        sourceNodeId: edge.source_node_id,
        targetNodeId: edge.target_node_id,
        sourceAnchorId: edge.source_anchor_id,
        targetAnchorId: edge.target_anchor_id,
        startPoint: edge.start_point,
        endPoint: edge.end_point,
        pointsList: edge.points,
        text: edge.label_position && edge.label
          ? { value: edge.label, ...edge.label_position }
          : edge.label || undefined,
        zIndex: edge.z_index,
      }
    }),
  }
}

export function fromLogicFlowData(data: LogicFlow.GraphData, partNames: ReadonlyMap<string, string>): ProcessFlow {
  const nodes = data.nodes.map(toBusinessNode)
  const nodesById = nodeGeometryById(nodes, partNames)
  const edges = data.edges.map(edge => toBusinessEdge(edge, nodesById))
  return { schema_version: PROCESS_FLOW_SCHEMA_VERSION, nodes, edges }
}

function toBusinessNode(node: LogicFlow.NodeData): FlowNode {
  const base = {
    id: node.id, x: node.x, y: node.y, label: textValue(node.text),
    label_position: textPosition(node.text), z_index: node.zIndex, rotation: node.rotate,
  }
  const properties = node.properties ?? {}
  if (node.type === 'part' && typeof properties.partCode === 'string') {
    return { ...base, type: 'part', part_code: properties.partCode }
  }
  if (node.type === 'department' && typeof properties.departmentCode === 'string' && properties.departmentCode) {
    return { ...base, type: 'department', department_code: properties.departmentCode,
      inspection_type: inspectionType(properties.inspectionType) }
  }
  throw new Error(`节点类型或来源资料不完整：${node.id}`)
}

function toBusinessEdge(edge: LogicFlow.EdgeData, nodesById: Map<string, NodeGeometry>): FlowEdge {
  return normalizeEdgeAnchor({
    id: edge.id,
    edge_type: 'polyline',
    source_node_id: edge.sourceNodeId,
    target_node_id: edge.targetNodeId,
    source_anchor_id: edge.sourceAnchorId,
    target_anchor_id: edge.targetAnchorId,
    start_point: edge.startPoint,
    end_point: edge.endPoint,
    points: edge.pointsList?.map(({ x, y }) => ({ x, y })),
    label: textValue(edge.text) || undefined,
    label_position: textPosition(edge.text),
    z_index: edge.zIndex,
  }, nodesById)
}

function textValue(text: LogicFlow.TextConfig | string | undefined): string {
  return typeof text === 'string' ? text : text?.value ?? ''
}

function textPosition(text: LogicFlow.TextConfig | string | undefined): FlowPoint | undefined {
  return typeof text === 'object' ? { x: text.x, y: text.y } : undefined
}

type NodeGeometry = Parameters<typeof processFlowNodeAnchors>[0]
type NodeAnchor = { id: string; point: FlowPoint }

function nodeGeometryById(nodes: FlowNode[], partNames: ReadonlyMap<string, string>) {
  return new Map(nodes.map(node => {
    const label = processFlowDisplayLabel(node.label,
      node.type === 'part' ? partNames.get(node.part_code) : undefined,
      node.type === 'department' ? node.department_code : undefined)
    const { id, x, y } = node
    return [id, { id, x, y, ...processFlowNodeSize(label) }]
  }))
}

function normalizeEdgeAnchor(edge: FlowEdge, nodesById: Map<string, NodeGeometry>): FlowEdge {
  const source = nodesById.get(edge.source_node_id)
  const target = nodesById.get(edge.target_node_id)
  if (!source || !target) return { ...edge }

  const sourceAnchor = resolveAnchor(source, 1, edge.source_anchor_id, edge.start_point)
  const targetAnchor = resolveAnchor(target, 3, edge.target_anchor_id, edge.end_point)
  return {
    ...edge,
    source_anchor_id: sourceAnchor.id,
    target_anchor_id: targetAnchor.id,
    start_point: sourceAnchor.point,
    end_point: targetAnchor.point,
    points: edge.points?.length
      ? rebasePolylineEndpoints(edge.points, sourceAnchor.point, targetAnchor.point, sourceAnchor.id, targetAnchor.id)
      : undefined,
  }
}

function resolveAnchor(
  node: NodeGeometry,
  side: 1 | 3,
  anchorId?: string,
  referencePoint?: FlowPoint,
): { id: string; point: FlowPoint } {
  const anchors = processFlowNodeAnchors(node).map(({ id, x, y }) => ({ id, point: { x, y } }))
  const matched = anchorId ? anchors.find(anchor => anchor.id === anchorId) : undefined
  if (matched) return matched
  if (referencePoint) return nearestAnchor(anchors, referencePoint)
  return anchors[side]!
}

function nearestAnchor(
  anchors: NodeAnchor[],
  point: FlowPoint,
): { id: string; point: FlowPoint } {
  return anchors.reduce((best, anchor) => (
    distance(anchor.point, point) < distance(best.point, point) ? anchor : best
  ))
}

function distance(a: FlowPoint, b: FlowPoint): number {
  return (a.x - b.x) ** 2 + (a.y - b.y) ** 2
}
