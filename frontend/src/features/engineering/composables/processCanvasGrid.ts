import type LogicFlow from '@logicflow/core'

import { PROCESS_FLOW_GRID_SIZE } from '@/shared/process-flow/appearance'
import { ProcessPolylineEdgeModel } from '@/shared/process-flow/registerNodes'

function snapCoordinate(value: number) {
  return Math.round(value / PROCESS_FLOW_GRID_SIZE) * PROCESS_FLOW_GRID_SIZE
}

export function snapNodeToGrid(logicFlow: LogicFlow, nodeId: string) {
  const node = logicFlow.getNodeModelById(nodeId)
  if (!node) return
  const x = snapCoordinate(node.x)
  const y = snapCoordinate(node.y)
  if (x !== node.x || y !== node.y) {
    logicFlow.graphModel.moveNode2Coordinate(nodeId, x, y, true)
  }
}

export function snapSelectionToGrid(logicFlow: LogicFlow, anchorNodeId?: string) {
  const selectedNodes = logicFlow.getSelectElements().nodes
  const anchor = anchorNodeId
    ? selectedNodes.find(node => node.id === anchorNodeId)
    : selectedNodes[0]
  if (!anchor) {
    if (anchorNodeId) snapNodeToGrid(logicFlow, anchorNodeId)
    return
  }
  const deltaX = snapCoordinate(anchor.x) - anchor.x
  const deltaY = snapCoordinate(anchor.y) - anchor.y
  if (deltaX === 0 && deltaY === 0) return
  selectedNodes.forEach((node) => {
    logicFlow.graphModel.moveNode2Coordinate(node.id, node.x + deltaX, node.y + deltaY, true)
  })
}

export function replanConnectedEdges(logicFlow: LogicFlow, nodeIds: string[]) {
  const movedNodeIds = new Set(nodeIds)
  logicFlow.graphModel.edges.forEach((edge) => {
    if (!(edge instanceof ProcessPolylineEdgeModel)
      || (!movedNodeIds.has(edge.sourceNodeId) && !movedNodeIds.has(edge.targetNodeId))) return
    edge.updatePoints()
  })
}
