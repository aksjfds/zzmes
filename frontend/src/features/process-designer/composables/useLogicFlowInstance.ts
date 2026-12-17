import { nextTick, onBeforeUnmount, onMounted, shallowRef, watch, type Ref } from 'vue'
import LogicFlow from '@logicflow/core'
import { Control, Menu } from '@logicflow/extension'
import type { ProductionOperation } from '@/features/production-departments'
import { registerProcessNodes } from '@/shared/process-flow/registerNodes'
import { fromLogicFlowData, toLogicFlowData } from '@/shared/process-flow/adapter'
import { processRouteNumbers } from '@/shared/process-flow/routeNumbers'
import { PROCESS_FLOW_GRID_SIZE } from '@/shared/process-flow/appearance'
import { inspectionType } from '@/shared/process-flow/types'
import { updateProcessCanvasScale } from '@/shared/process-flow/nodeTextScale'
import { PROCESS_FLOW_MIN_CANVAS_SCALE, refreshProcessEdgeEndpoints } from '@/shared/process-flow/canvasDisplay'
import type { ProcessFlow } from '../domain/types'
import { createCanvasPointerInteractions } from './canvasPointerInteractions'
import { planAutoConnections } from './processAutoConnect'
import { replanConnectedEdges, snapNodeToGrid, snapSelectionToGrid } from './processCanvasGrid'
import { createProcessCanvasKeyboard } from './processCanvasKeyboard'
import { currentNodeChoice, nodeChoices, type NodeChoiceKind } from './processDepartmentNodes'

type Callbacks = {
  initialFlow: () => ProcessFlow
  partNames: () => ReadonlyMap<string, string>
  departmentNodes: () => readonly ProductionOperation[]
  readonly?: () => boolean
  onChange: (flow: ProcessFlow) => void
  onConnectionError: (message: string) => void
  onChooseNode: (nodeId: string, kind: NodeChoiceKind, value?: string) => void
}

type SelectedElements = ReturnType<LogicFlow['getSelectElements']>

export function useLogicFlowInstance(container: Ref<HTMLDivElement | undefined>, callbacks: Callbacks) {
  const instance = shallowRef<LogicFlow | null>(null)
  let resizeObserver: ResizeObserver | null = null
  let resizeFrame: number | null = null
  let applyingDisplayProperties = false
  let editingGraph = false
  let graphChangeQueued = false
  let routeNumbersDirty = false
  let panElement: HTMLDivElement | null = null
  const pointerInteractions = createCanvasPointerInteractions({
    container: () => panElement,
    logicFlow: () => instance.value,
    fitCanvas: fitCanvasToContent,
  })
  const keyboard = createProcessCanvasKeyboard({
    instance: () => instance.value,
    departments: callbacks.departmentNodes,
    readonly: () => callbacks.readonly?.() ?? false,
    editGraph,
  })

  function fitCanvasToContent(lf: LogicFlow) {
    requestAnimationFrame(() => {
      if (instance.value !== lf) return
      lf.fitView(48, 48)
      refreshNodeReadability(lf)
    })
  }

  function editGraph(update: () => void) {
    editingGraph = true
    try {
      update()
    } finally {
      editingGraph = false
    }
    queueGraphChange(true)
  }

  function autoConnectSelectedNodes(lf: LogicFlow) {
    planAutoConnections(lf, callbacks.onConnectionError, edges => editGraph(() => {
      edges.forEach(edge => lf.addEdge({ type: 'polyline', ...edge }))
      lf.clearSelectElements()
    }))
  }

  function deleteSelectedNodes(lf: LogicFlow, elements?: SelectedElements) {
    const selectedNodes = elements?.nodes ?? lf.getSelectElements().nodes
    if (!selectedNodes.length) return
    editGraph(() => {
      lf.clearSelectElements()
      selectedNodes.forEach(node => lf.deleteNode(node.id))
    })
  }

  function updateDisplayProperties(update: () => void) {
    applyingDisplayProperties = true
    try {
      update()
    } finally {
      applyingDisplayProperties = false
    }
  }

  watch(callbacks.partNames, names => {
    const lf = instance.value
    if (!lf) return
    updateDisplayProperties(() => {
      const changedNodes = new Set<string>()
      for (const node of lf.graphModel.nodes) {
        const id = node.properties.partCode
        if (typeof id !== 'string') continue
        const partDisplayName = names.get(id) ?? null
        if (node.properties.partDisplayName === partDisplayName) continue
        lf.setProperties(node.id, { partDisplayName })
        changedNodes.add(node.id)
      }
      if (changedNodes.size) refreshProcessEdgeEndpoints(lf, changedNodes)
    })
  })

  function refreshNodeReadability(lf: LogicFlow) {
    requestAnimationFrame(() => {
      if (!container.value || instance.value !== lf) return
      updateProcessCanvasScale(
        container.value,
        lf.graphModel.transformModel.SCALE_X,
      )
    })
  }

  function resizeCanvas() {
    if (resizeFrame !== null) cancelAnimationFrame(resizeFrame)
    resizeFrame = requestAnimationFrame(() => {
      resizeFrame = null
      const element = container.value
      const lf = instance.value
      if (!element || !lf) return
      lf.resize(element.clientWidth, element.clientHeight)
    })
  }

  function setReadonly(readonly: boolean) {
    const lf = instance.value
    if (!lf) return
    if (readonly) keyboard.reset()
    lf.updateEditConfig({
      adjustEdge: !readonly,
      adjustEdgeEnd: !readonly,
      adjustEdgeMiddle: !readonly,
      adjustEdgeStart: !readonly,
      adjustEdgeStartAndEnd: !readonly,
      adjustNodePosition: !readonly,
      allowResize: false,
      allowRotate: !readonly,
      edgeTextDraggable: !readonly,
      edgeTextEdit: !readonly,
      hideAnchors: readonly,
      nodeTextDraggable: false,
      nodeTextEdit: false,
      stopMoveGraph: true,
      stopScrollGraph: true,
      stopZoomGraph: true,
      textDraggable: !readonly,
      textEdit: !readonly,
      snapGrid: false,
    })
    const menu = lf.extension.menu as Menu
    menu.setMenuConfig({
      nodeMenu: readonly
        ? []
        : [
            { text: '自动连接', callback: () => autoConnectSelectedNodes(lf) },
            { text: '删除节点', callback: (node: { id: string }) => lf.deleteNode(node.id) },
          ],
      edgeMenu: readonly
        ? []
        : [{ text: '删除连线', callback: (edge: { id: string }) => lf.deleteEdge(edge.id) }],
      graphMenu: [],
      selectionMenu: readonly
        ? []
        : [
            { text: '自动连接', callback: () => autoConnectSelectedNodes(lf) },
            { text: '删除所选节点', callback: (elements: SelectedElements) => deleteSelectedNodes(lf, elements) },
          ],
    })
  }

  function currentFlow() {
    if (!instance.value) return callbacks.initialFlow()
    return fromLogicFlowData(instance.value.getGraphRawData(), callbacks.partNames())
  }

  function chooseNode(nodeId: string, onlyIfUnset: boolean) {
    if (callbacks.readonly?.()) return
    const node = instance.value?.getNodeModelById(nodeId)
    if (!node) return
    const choice = currentNodeChoice(node.properties.departmentCode, node.text.value, node.properties.inspectionType)
    if (choice && (!onlyIfUnset || !choice.value)) callbacks.onChooseNode(nodeId, choice.kind, choice.value)
  }

  function setNodeChoice(nodeId: string, kind: NodeChoiceKind, value: string) {
    const lf = instance.value
    const node = lf?.getNodeModelById(nodeId)
    if (!lf || !node || callbacks.readonly?.()) return
    const current = currentNodeChoice(node.properties.departmentCode, node.text.value, node.properties.inspectionType)
    const choice = nodeChoices[kind].options.find(option => option.value === value)
    if (!choice || current?.kind !== kind || current.value === value) return
    editGraph(() => {
      if (kind === 'qc') lf.setProperties(nodeId, { inspectionType: inspectionType(value) })
      if (kind === 'warehouse') lf.setProperties(nodeId, { departmentCode: value })
      lf.updateText(nodeId, kind === 'warehouse' && value === 'warehouse' ? '入库' : choice.label)
      node.setAttributes()
      refreshProcessEdgeEndpoints(lf, new Set([nodeId]))
      replanConnectedEdges(lf, [nodeId])
    })
  }

  function emitChange(updateRouteNumbers = true) {
    const flow = currentFlow()
    const lf = instance.value
    if (lf && updateRouteNumbers) {
      const routeNumbers = processRouteNumbers(flow)
      updateDisplayProperties(() => {
        for (const node of lf.graphModel.nodes) {
          const routeNumber = routeNumbers.get(node.id) ?? null
          if (node.properties.routeNumber !== routeNumber) lf.setProperties(node.id, { routeNumber })
        }
      })
    }
    callbacks.onChange(flow)
  }

  function queueGraphChange(updateRouteNumbers: boolean) {
    routeNumbersDirty ||= updateRouteNumbers
    if (graphChangeQueued) return
    graphChangeQueued = true
    queueMicrotask(() => {
      if (!graphChangeQueued) return
      graphChangeQueued = false
      const update = routeNumbersDirty
      routeNumbersDirty = false
      if (!instance.value) return
      emitChange(update)
      refreshNodeReadability(instance.value)
    })
  }

  function renderFlow(flow: ProcessFlow) {
    graphChangeQueued = routeNumbersDirty = false
    keyboard.reset()
    const lf = instance.value
    if (lf) {
      lf.renderRawData(toLogicFlowData(flow, callbacks.partNames()))
      refreshProcessEdgeEndpoints(lf)
      refreshNodeReadability(lf)
    }
  }

  onMounted(async () => {
    await nextTick()
    if (!container.value) return
    const lf = new LogicFlow({
      container: container.value,
      grid: { size: PROCESS_FLOW_GRID_SIZE, visible: false },
      snapGrid: false,
      edgeType: 'polyline',
      keyboard: { enabled: true },
      stopMoveGraph: true,
      stopScrollGraph: true,
      stopZoomGraph: true,
      guards: {
        beforeClone: (data) => !(callbacks.readonly?.() ?? false)
          && ('type' in data ? data.type !== 'part' : data.nodes.every(node => node.type !== 'part')),
        beforeDelete: () => !(callbacks.readonly?.() ?? false),
      },
      plugins: [Control, Menu],
    })
    instance.value = lf
    lf.setZoomMiniSize(PROCESS_FLOW_MIN_CANVAS_SCALE)
    registerProcessNodes(lf)
    setReadonly(callbacks.readonly?.() ?? false)
    panElement = container.value
    pointerInteractions.bind(panElement)
    lf.on('node:click', ({ data }) => {
      if (!callbacks.readonly?.()) lf.container.focus({ preventScroll: true })
      chooseNode(data.id, true)
    })
    lf.on('node:dbclick', ({ data }) => chooseNode(data.id, false))
    lf.on('edge:add', () => {
      if (!editingGraph) queueGraphChange(true)
    })
    lf.on('node:add,node:dnd-add', ({ data }) => {
      snapNodeToGrid(lf, data.id)
      queueMicrotask(() => { if (instance.value === lf) chooseNode(data.id, true) })
    })
    lf.on('node:drop', ({ data }) => {
      snapSelectionToGrid(lf, data.id)
      const selectedNodeIds = lf.getSelectElements().nodes.map(node => node.id)
      replanConnectedEdges(lf, selectedNodeIds.length ? selectedNodeIds : [data.id])
    })
    lf.on('selection:drop', () => {
      snapSelectionToGrid(lf)
      replanConnectedEdges(
        lf,
        lf.getSelectElements().nodes.map(node => node.id),
      )
    })
    lf.on(
      'node:add,node:dnd-add,node:delete,edge:delete,node:properties-change,edge:exchange-node',
      () => {
        if (applyingDisplayProperties || editingGraph) return
        queueGraphChange(true)
      },
    )
    lf.on('node:drop,selection:drop,node:rotate,edge:adjust,text:update', () => {
      if (!applyingDisplayProperties && !editingGraph) queueGraphChange(false)
    })
    lf.on('connection:not-allowed', ({ msg }) => {
      callbacks.onConnectionError(msg || '连线不符合流程规则')
    })
    lf.on('graph:transform', ({ type, transform }) => {
      if (container.value) updateProcessCanvasScale(container.value, transform.SCALE_X)
      if (type === 'resetZoom') {
        fitCanvasToContent(lf)
      }
    })
    renderFlow(callbacks.initialFlow())
    resizeObserver = new ResizeObserver(resizeCanvas)
    resizeObserver.observe(container.value)
    resizeCanvas()
    fitCanvasToContent(lf)
  })

  onBeforeUnmount(() => {
    pointerInteractions.dispose(panElement)
    panElement = null
    resizeObserver?.disconnect()
    resizeObserver = null
    if (resizeFrame !== null) cancelAnimationFrame(resizeFrame)
    resizeFrame = null
    instance.value?.destroy()
    instance.value = null
  })

  return {
    currentFlow,
    handleKeydown: keyboard.handleKeydown,
    instance,
    renderFlow,
    setReadonly,
    setNodeChoice,
  }
}
