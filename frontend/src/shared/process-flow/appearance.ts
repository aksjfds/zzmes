import { getTextWidth } from '@logicflow/core'
import { outsourceProcessNames, outsourceProcessOf } from '@/shared/outsourcing/processes'

export const PROCESS_FLOW_GRID_SIZE = 10
export const PROCESS_FLOW_FONT_SIZE = 14
export const PROCESS_FLOW_FONT_FAMILY = 'Arial, sans-serif'
export const PROCESS_FLOW_LABEL_WEIGHT = 500
export const PROCESS_FLOW_LABEL_PADDING = PROCESS_FLOW_FONT_SIZE * 0.875
export const PROCESS_FLOW_NODE_HEIGHT = PROCESS_FLOW_FONT_SIZE * 2.5
export const PROCESS_FLOW_ICON_WIDTH = PROCESS_FLOW_NODE_HEIGHT
export const PROCESS_FLOW_NODE_BORDER = '#999'
export const PROCESS_FLOW_NODE_ACTIVE = '#ff7f0e'
export const OUTSOURCE_NODE_NAME = '外发'

export function processFlowDisplayLabel(label: string, partName?: unknown, departmentCode?: unknown) {
  if (departmentCode === 'warehouse') return '入库'
  if (departmentCode === 'outsource') {
    const process = outsourceProcessOf(label)
    return process ? `${OUTSOURCE_NODE_NAME} · ${outsourceProcessNames[process]}` : OUTSOURCE_NODE_NAME
  }
  return (typeof partName === 'string' ? partName : label).replace(/\s+/g, ' ').trim()
}

export function processFlowNodeSize(label: string) {
  const font = `${PROCESS_FLOW_LABEL_WEIGHT} ${PROCESS_FLOW_FONT_SIZE}px ${PROCESS_FLOW_FONT_FAMILY}`
  const textWidth = getTextWidth(label, font)
  return {
    width: Math.ceil(textWidth + PROCESS_FLOW_ICON_WIDTH + 2 * PROCESS_FLOW_LABEL_PADDING),
    height: PROCESS_FLOW_NODE_HEIGHT,
  }
}

type NodeGeometry = { id: string; x: number; y: number; width: number; height: number }

export function nextProcessNodePosition(nodes: Iterable<NodeGeometry>, source: NodeGeometry, size: Pick<NodeGeometry, 'width' | 'height'>, direction: number, movingId?: string) {
  const horizontal = direction % 2 === 1
  const axis = horizontal ? 'x' : 'y'
  const acrossAxis = horizontal ? 'y' : 'x'
  const length = horizontal ? 'width' : 'height'
  const breadth = horizontal ? 'height' : 'width'
  const sign = direction === 0 || direction === 3 ? -1 : 1
  const gap = 4 * PROCESS_FLOW_GRID_SIZE
  const across = Math.round(source[acrossAxis] / PROCESS_FLOW_GRID_SIZE) * PROCESS_FLOW_GRID_SIZE
  const onGrid = (value: number) => Math.ceil(value / PROCESS_FLOW_GRID_SIZE) * PROCESS_FLOW_GRID_SIZE
  let along = onGrid(sign * source[axis] + (source[length] + size[length]) / 2 + gap)
  const blockedIntervals = [...nodes]
    .filter(node => node.id !== movingId
      && Math.abs(node[acrossAxis] - across) < (node[breadth] + size[breadth] + gap) / 2)
    .map(node => {
      const center = sign * node[axis]
      const clearance = (node[length] + size[length] + gap) / 2
      return { start: center - clearance, end: center + clearance }
    })
    .sort((a, b) => a.start - b.start)
  for (const { start, end } of blockedIntervals) {
    if (along <= start) break
    if (along < end) along = onGrid(end)
  }
  return horizontal ? { x: sign * along, y: across } : { x: across, y: sign * along }
}

export function processFlowNodeAnchors(node: NodeGeometry) {
  const { id, x, y, width, height } = node
  return [
    { id: `${id}_0`, name: 'top', x, y: y - height / 2 },
    { id: `${id}_1`, name: 'right', x: x + width / 2, y },
    { id: `${id}_2`, name: 'bottom', x, y: y + height / 2 },
    { id: `${id}_3`, name: 'left', x: x - width / 2, y },
  ]
}

export const processNodeColors = {
  part: { label: '配件', fill: '#bdc3f7' },
  department: { label: '冲压 / 外购入库', fill: '#fdd0a2' },
  processing: { label: '加工与装配', fill: '#f1aaa8' },
  outsource: { label: OUTSOURCE_NODE_NAME, fill: '#a5e4e8' },
  finished: { label: '成品入库', fill: '#bfe7c5' },
  qc: { label: '质检', fill: '#e2d96e' },
  warehouse: { label: '入库', fill: '#a6bbcf' },
}

export const processNodeLegend = [
  processNodeColors.part, processNodeColors.department, processNodeColors.processing,
  processNodeColors.outsource, processNodeColors.finished, processNodeColors.qc, processNodeColors.warehouse,
]

export function processDepartmentColors(code: unknown) {
  switch (code) {
    case 'OP-NC':
    case 'OP-DRILL':
    case 'OP-CNC':
    case 'OP-GRINDING':
    case 'OP-VIBRATION':
    case 'OP-ASSEMBLY':
    case 'OP-LASER':
      return processNodeColors.processing
    case 'finished':
    case 'qc':
    case 'warehouse':
    case 'outsource':
      return processNodeColors[code]
    default: return processNodeColors.department
  }
}
