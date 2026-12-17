import type LogicFlow from '@logicflow/core'
import type { ProductionOperation } from '@/features/production-departments'
import { nextProcessNodePosition, processFlowNodeSize } from '@/shared/process-flow/appearance'
import { ProcessPolylineEdgeModel } from '@/shared/process-flow/registerNodes'
import { replanConnectedEdges } from './processCanvasGrid'
import { departmentShortcutKey } from '../domain/productRoute'
import { processDepartmentLabel, processDepartmentNodeConfig } from './processDepartmentNodes'

const directionKeys = ['ArrowUp', 'ArrowRight', 'ArrowDown', 'ArrowLeft']
const defaultDirection = 1

type NodeModel = NonNullable<ReturnType<LogicFlow['getNodeModelById']>>

function revealNode(lf: LogicFlow, node: NodeModel) {
  const { transformModel, width, height } = lf.graphModel
  const [left, top] = transformModel.CanvasPointToHtmlPoint([node.x - node.width / 2, node.y - node.height / 2])
  const [right, bottom] = transformModel.CanvasPointToHtmlPoint([node.x + node.width / 2, node.y + node.height / 2])
  if (left < 0 || top < 0 || right > width || bottom > height) lf.focusOn({ id: node.id })
}

export function createProcessCanvasKeyboard(options: {
  instance: () => LogicFlow | null
  departments: () => readonly ProductionOperation[]
  readonly: () => boolean
  editGraph: (update: () => void) => void
}) {
  const links = new Map<string, string>()
  let resumed: { nodeId: string; direction: number } | null = null

  function append(lf: LogicFlow, source: NodeModel, department: ProductionOperation, direction: number) {
    const size = processFlowNodeSize(processDepartmentLabel(department))
    const position = nextProcessNodePosition(lf.graphModel.nodes, source, size, direction)
    options.editGraph(() => {
      const target = lf.addNode({ ...processDepartmentNodeConfig(department), ...position })
      const edge = lf.addEdge({
        type: 'polyline', sourceNodeId: source.id, targetNodeId: target.id,
        sourceAnchorId: source.anchors[direction]!.id, targetAnchorId: target.anchors[(direction + 2) % 4]!.id,
      })
      links.set(target.id, edge.id)
      resumed = null
      lf.selectElementById(target.id)
      revealNode(lf, target)
      lf.container.focus({ preventScroll: true })
    })
  }

  function reposition(lf: LogicFlow, edge: ProcessPolylineEdgeModel, direction: number) {
    const { sourceNode, targetNode } = edge
    const position = nextProcessNodePosition(lf.graphModel.nodes, sourceNode, targetNode, direction, targetNode.id)
    const sourceAnchor = sourceNode.anchors[direction]!
    const targetAnchorIndex = (direction + 2) % 4
    if (position.x === targetNode.x && position.y === targetNode.y
      && edge.sourceAnchorId === sourceAnchor.id && edge.targetAnchorId === targetNode.anchors[targetAnchorIndex]!.id) return

    options.editGraph(() => {
      lf.graphModel.moveNode2Coordinate(targetNode.id, position.x, position.y, true)
      const targetAnchor = targetNode.anchors[targetAnchorIndex]!
      edge.updateAttributes({
        sourceAnchorId: sourceAnchor.id, targetAnchorId: targetAnchor.id,
        startPoint: { x: sourceAnchor.x, y: sourceAnchor.y }, endPoint: { x: targetAnchor.x, y: targetAnchor.y },
      })
      replanConnectedEdges(lf, [targetNode.id])
      revealNode(lf, targetNode)
    })
  }

  function linkDirection(edge: ProcessPolylineEdgeModel) {
    const direction = edge.sourceNode.anchors.findIndex(anchor => anchor.id === edge.sourceAnchorId)
    return direction < 0 ? defaultDirection : direction
  }

  function deleteFromChain(lf: LogicFlow, node: NodeModel, edge: ProcessPolylineEdgeModel) {
    const previous = edge.sourceNode
    const direction = linkDirection(edge)
    options.editGraph(() => {
      if (!lf.deleteNode(node.id)) return
      links.delete(node.id)
      resumed = { nodeId: previous.id, direction }
      lf.selectElementById(previous.id)
      revealNode(lf, previous)
      lf.container.focus({ preventScroll: true })
    })
  }

  function handleKeydown(event: KeyboardEvent) {
    const lf = options.instance()
    if (!lf || options.readonly() || event.defaultPrevented || event.isComposing
      || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey
      || (event.target instanceof Element && event.target.closest('input, textarea, select, button, [contenteditable], .lf-control, .lf-menu'))) return

    const direction = directionKeys.indexOf(event.key)
    const backspace = event.key === 'Backspace'
    const key = event.key.toUpperCase()
    const department = options.departments().find(item => departmentShortcutKey(item) === key)
    if (direction < 0 && !department && !backspace) return

    const { nodes, edges } = lf.getSelectElements(true)
    if (nodes.length !== 1 || edges.length) return
    const node = lf.getNodeModelById(nodes[0]!.id)
    if (!node?.isHittable) return
    const edgeId = links.get(node.id)
    const previousEdge = edgeId === undefined ? undefined : lf.getEdgeModelById(edgeId)
    const link = previousEdge instanceof ProcessPolylineEdgeModel && previousEdge.targetNodeId === node.id ? previousEdge : undefined
    const continuation = resumed?.nodeId === node.id ? resumed : null
    const appendDirection = continuation?.direction ?? (link ? linkDirection(link) : defaultDirection)
    if (!department && !link && !(backspace && continuation)) return

    event.preventDefault()
    event.stopPropagation()
    if (event.repeat) return
    if (backspace) {
      if (link) deleteFromChain(lf, node, link)
    } else if (department) {
      append(lf, node, department, appendDirection)
    } else if (link) {
      reposition(lf, link, direction)
    }
  }

  return { handleKeydown, reset: () => { links.clear(); resumed = null } }
}
