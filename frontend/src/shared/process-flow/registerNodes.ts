import LogicFlow, {
  PolylineEdge,
  PolylineEdgeModel,
  RectNode,
  RectNodeModel,
  h,
} from '@logicflow/core'
import { readFlowColors } from '@/shared/theme/flowColors'
import {
  PROCESS_FLOW_FONT_FAMILY, PROCESS_FLOW_FONT_SIZE, PROCESS_FLOW_ICON_WIDTH, PROCESS_FLOW_LABEL_WEIGHT,
  PROCESS_FLOW_NODE_ACTIVE, PROCESS_FLOW_NODE_BORDER, processDepartmentColors, processFlowDisplayLabel,
  processFlowNodeAnchors, processFlowNodeSize, processNodeColors,
} from './appearance'
import { obstacleAwarePoints } from './routePolyline'

const nodeTextAttributes = {
  fill: '#333', fontFamily: PROCESS_FLOW_FONT_FAMILY, fontSize: PROCESS_FLOW_FONT_SIZE,
  textAnchor: 'middle', dominantBaseline: 'central',
}

export class ProcessPolylineEdgeModel extends PolylineEdgeModel {
  getEdgeStyle() {
    return {
      ...super.getEdgeStyle(),
      stroke: this.isHovered || this.isSelected ? '#33dd89' : '#000',
      strokeWidth: 1,
      strokeDasharray: 'none',
    }
  }

  updatePoints() {
    this.updatePath(obstacleAwarePoints(
      { ...this.startPoint },
      { ...this.endPoint },
      this.sourceAnchorId,
      this.targetAnchorId,
      this.sourceNodeId,
      this.targetNodeId,
      this.graphModel.nodes,
    ))
  }
}

class ProcessNodeView extends RectNode {
  getShape() {
    const { x, y, width, height, radius, properties, text } = this.props.model
    const left = x - width / 2
    const top = y - height / 2
    const bottom = top + height
    const divider = left + PROCESS_FLOW_ICON_WIDTH
    const strip = `M ${divider} ${top} H ${left + radius} Q ${left} ${top} ${left} ${top + radius} V ${bottom - radius} Q ${left} ${bottom} ${left + radius} ${bottom} H ${divider} Z`
    const number = typeof properties.routeNumber === 'number' ? String(properties.routeNumber) : ''
    return h('g', null, [
      super.getShape(),
      h('g', { className: 'process-node-icon', pointerEvents: 'none', 'aria-hidden': 'true' }, [
        h('path', { d: strip, fill: '#000', fillOpacity: 0.05 }),
        h('line', { x1: divider, x2: divider, y1: top + 1, y2: bottom - 1, stroke: '#000', strokeOpacity: 0.1 }),
        h('text', { ...nodeTextAttributes, x: left + PROCESS_FLOW_ICON_WIDTH / 2, y, fontWeight: 600 }, number),
      ]),
      h('g', { className: 'process-node-label', pointerEvents: 'none' },
        h('text', { ...nodeTextAttributes, x: x + PROCESS_FLOW_ICON_WIDTH / 2, y, fontWeight: PROCESS_FLOW_LABEL_WEIGHT },
          processFlowDisplayLabel(text.value, properties.partDisplayName, properties.departmentCode)),
      ),
    ])
  }

  getText() { return null }

  getAnchorShape(anchor?: Parameters<RectNode['getAnchorShape']>[0]) {
    if (!anchor) return null
    return h('rect', { className: 'process-node-port', x: anchor.x - 5, y: anchor.y - 5, width: 10, height: 10, rx: 3 })
  }
}

export function registerProcessNodes(lf: LogicFlow) {
  const flowColors = readFlowColors()
  lf.setTheme({
    edgeText: { ...lf.graphModel.theme.edgeText, color: flowColors.text },
    arrow: { offset: 6, verticalLength: 3 },
    outline: { stroke: 'transparent', hover: { stroke: 'transparent' } },
    edgeOutline: { stroke: 'transparent' },
  })

  class ProcessNodeModel extends RectNodeModel {
    get colors() { return processDepartmentColors(this.properties.departmentCode) }

    setAttributes() {
      const { partDisplayName, departmentCode } = this.properties
      const label = processFlowDisplayLabel(this.text.value, partDisplayName, departmentCode)
      const { width, height } = processFlowNodeSize(label)
      this.width = width
      this.height = height
      this.radius = 5
    }

    getNodeStyle() {
      return {
        ...super.getNodeStyle(), fill: this.colors.fill,
        stroke: this.isSelected ? PROCESS_FLOW_NODE_ACTIVE : PROCESS_FLOW_NODE_BORDER,
        strokeWidth: this.isSelected ? 2 : 1,
      }
    }

    getDefaultAnchor() {
      return processFlowNodeAnchors(this)
    }
  }

  class PartNodeModel extends ProcessNodeModel {
    get colors() { return processNodeColors.part }

    initNodeData(data: LogicFlow.NodeConfig) {
      super.initNodeData(data)
      this.targetRules.push({ message: '配件是起点，不能接入连线', validate: () => false })
    }
  }

  lf.batchRegister([
    { type: 'polyline', view: PolylineEdge, model: ProcessPolylineEdgeModel },
    { type: 'part', view: ProcessNodeView, model: PartNodeModel },
    { type: 'department', view: ProcessNodeView, model: ProcessNodeModel },
  ])
}
