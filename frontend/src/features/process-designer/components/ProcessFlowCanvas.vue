<script setup lang="ts">
import { SelectDialog } from '@/shared/dialog'
import { computed, ref, toRaw, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type LogicFlow from '@logicflow/core'
import type { ProductionOperation } from '@/features/production-departments'
import type { BomItem, ProcessFlow } from '../domain/types'
import { nodeChoices, processDepartmentNodeConfig, type NodeChoiceKind } from '../composables/processDepartmentNodes'
import { useLogicFlowInstance } from '../composables/useLogicFlowInstance'
import { PROCESS_FLOW_GRID_SIZE } from '@/shared/process-flow/appearance'

const props = defineProps<{ modelValue: ProcessFlow; bomItems: Pick<BomItem, 'part_code' | 'part_name'>[]; departmentNodes?: ProductionOperation[]; readonly?: boolean }>()
const emit = defineEmits<{
  'update:modelValue': [flow: ProcessFlow]
}>()
const containerRef = ref<HTMLDivElement>()
const choiceOptions = ref<HTMLDivElement>()
const choosing = ref<{ nodeId: string; kind: NodeChoiceKind; value?: string }>()
const choiceConfig = computed(() => choosing.value && nodeChoices[choosing.value.kind])
const choiceDialog = computed({
  get: () => !!choosing.value,
  set: (open: boolean) => { if (!open) choosing.value = undefined },
})
const partNames = computed(() => new Map(props.bomItems.map(part => [part.part_code, part.part_name])))
let emittedFlow: ProcessFlow | undefined
const {
  currentFlow, handleKeydown, instance, renderFlow, setReadonly, setNodeChoice,
} = useLogicFlowInstance(containerRef, {
  initialFlow: () => props.modelValue, readonly: () => Boolean(props.readonly),
  partNames: () => partNames.value,
  departmentNodes: () => props.departmentNodes ?? [],
  onChange: flow => { emittedFlow = flow; emit('update:modelValue', flow) },
  onConnectionError: message => ElMessage.error(message),
  onChooseNode: (nodeId, kind, value) => { choosing.value = { nodeId, kind, value } },
})
watch(() => props.readonly, value => {
  setReadonly(Boolean(value))
  if (value) choosing.value = undefined
})
watch(() => props.modelValue, (flow) => {
  const wasEmitted = toRaw(flow) === emittedFlow
  emittedFlow = undefined
  if (!instance.value || wasEmitted || JSON.stringify(currentFlow()) === JSON.stringify(flow)) return
  renderFlow(flow)
})

function partConfig(part: BomItem): LogicFlow.NodeConfig | undefined {
  if (!part.part_code || props.readonly) return
  if (currentFlow().nodes.some(node => node.type === 'part' && node.part_code === part.part_code)) {
    ElMessage.warning('配件已在流程图中')
    return
  }
  return {
    type: 'part', x: 0, y: 0, text: `${part.part_code} · ${part.part_name}`,
    properties: { partCode: part.part_code, partDisplayName: part.part_name },
  }
}
function dragPart(part: BomItem) {
  const config = partConfig(part)
  if (config) instance.value?.dnd.startDrag(config)
}
function dragDepartment(department: ProductionOperation) {
  if (!props.readonly) instance.value?.dnd.startDrag(processDepartmentNodeConfig(department))
}
function add(config?: LogicFlow.NodeConfig) {
  const lf = instance.value
  if (!lf || props.readonly || !config) return
  const nodes = lf.graphModel.nodes
  const x = nodes.length ? Math.max(...nodes.map(node => node.x + node.width)) + 3 * PROCESS_FLOW_GRID_SIZE : 0
  const node = lf.addNode({ ...config, x, y: 0 })
  lf.selectElementById(node.id)
  lf.focusOn({ id: node.id })
}
function addPart(part: BomItem) { add(partConfig(part)) }
function addDepartment(department: ProductionOperation) { add(processDepartmentNodeConfig(department)) }
function focusElement(id?: string) {
  const lf = instance.value
  if (!id || !lf) return
  if (!lf.getModelById(id)) return
  lf.selectElementById(id)
  lf.focusOn({ id })
}
function confirmNodeChoice() {
  const choice = choosing.value
  if (!choice?.value) return
  setNodeChoice(choice.nodeId, choice.kind, choice.value)
  choiceDialog.value = false
}

function handleChoiceKeydown(event: KeyboardEvent) {
  const choice = choosing.value
  if (!choice || choice.kind === 'warehouse' || event.defaultPrevented || event.isComposing
    || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return

  const index = /^[1-9]$/.test(event.key) ? Number(event.key) - 1 : -1
  const option = nodeChoices[choice.kind].options[index]
  if (option) {
    event.preventDefault()
    event.stopPropagation()
    choice.value = option.value
    const optionButton = choiceOptions.value?.children.item(index)
    if (optionButton instanceof HTMLButtonElement) optionButton.focus({ preventScroll: true })
    return
  }

  if (event.key !== 'Enter' || !choice.value) return
  const focusedButton = event.target instanceof Element ? event.target.closest('button') : null
  if (focusedButton && focusedButton.getAttribute('aria-pressed') !== 'true') return
  event.preventDefault()
  event.stopPropagation()
  if (!event.repeat) confirmNodeChoice()
}
defineExpose({ dragPart, addPart, dragDepartment, addDepartment, focusElement, getGraphData: currentFlow, renderFlow })
</script>

<template>
  <div ref="containerRef" class="flow-canvas" :class="{ 'is-readonly': readonly }" @keydown.capture="handleKeydown" />
  <SelectDialog v-model="choiceDialog" :title="choiceConfig?.title" @keydown.capture="handleChoiceKeydown" size="sm"
    :disabled="!choosing?.value" @confirm="confirmNodeChoice">
    <ElSelect v-if="choosing?.kind === 'warehouse' && choiceConfig" v-model="choosing.value" :aria-label="choiceConfig.title"
      :placeholder="choiceConfig.title" class="warehouse-choice">
      <ElOption v-for="option in choiceConfig.options" :key="option.value" :value="option.value" :label="option.label" />
    </ElSelect>
    <template v-else-if="choosing && choiceConfig">
      <div ref="choiceOptions" class="node-choice" role="group" :aria-label="choiceConfig.title">
        <button v-for="(option, index) in choiceConfig.options" :key="option.value" type="button" class="node-choice__option"
          :aria-pressed="choosing.value === option.value" :aria-keyshortcuts="String(index + 1)" @click="choosing.value = option.value" @dblclick="confirmNodeChoice">
          <kbd aria-hidden="true">{{ index + 1 }}</kbd>
          <span>{{ option.label }}</span>
        </button>
      </div>
      <p class="node-choice__hint">数字键选择 · Enter 确认</p>
    </template>
  </SelectDialog>
</template>

<style scoped>
.flow-canvas { position: relative; min-width: 0; height: clamp(540px, calc(100vh - 240px), 800px); background: #fff; touch-action: none; }
.warehouse-choice { width: 100%; }
.node-choice { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.node-choice__option {
  display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 8px 12px;
  border: 1px solid var(--erp-border); border-radius: var(--erp-radius); background: var(--el-bg-color);
  color: var(--erp-text); text-align: left; font: inherit; font-weight: 600; cursor: pointer;
}
.node-choice__option:is(:hover, :focus-visible) { background: var(--erp-primary-soft); }
.node-choice__option[aria-pressed="true"] { border-color: var(--erp-focus); background: var(--erp-primary-soft); color: var(--erp-primary); }
.node-choice__option kbd {
  display: grid; place-items: center; width: 24px; height: 24px; flex: none;
  border-radius: 6px; background: var(--el-fill-color-light); font: inherit; font-size: 12px;
}
.node-choice__option[aria-pressed="true"] kbd { background: var(--erp-primary); color: var(--el-color-white); }
.node-choice__hint { margin: 12px 0 0; color: var(--erp-text-secondary); font-size: 12px; }
.flow-canvas :deep(.lf-grid > svg) {
  background-color: #fff;
  background-image:
    linear-gradient(#e9e9e9 1px, transparent 1px),
    linear-gradient(90deg, #e9e9e9 1px, transparent 1px),
    linear-gradient(#f5f5f5 1px, transparent 1px),
    linear-gradient(90deg, #f5f5f5 1px, transparent 1px);
  background-size: 50px 50px, 50px 50px, 10px 10px, 10px 10px;
}
.flow-canvas :deep(.lf-edge path),
.flow-canvas :deep(.lf-edge polyline),
.flow-canvas :deep(.lf-node-content > g > rect),
.flow-canvas :deep(.lf-node-content > g > polygon) { vector-effect: non-scaling-stroke; }
.flow-canvas :deep(.lf-anchor) { pointer-events: all; transform: scale(var(--process-node-anchor-scale, 1)); transform-box: fill-box; transform-origin: center; }
.flow-canvas :deep(.process-node-port) { fill: #d9d9d9; stroke: #999; stroke-width: 1; cursor: crosshair; }
.flow-canvas :deep(.process-node-port:hover) { fill: #ff7f0e; stroke: #ff7f0e; }
.flow-canvas.is-readonly { cursor: grab; }
.flow-canvas.is-readonly:active { cursor: grabbing; }
.flow-canvas.is-middle-panning { cursor: grabbing; }
.flow-canvas :deep(.process-selection-box) { position: absolute; z-index: 20; pointer-events: none; border: 1px solid var(--erp-focus); background: color-mix(in srgb, var(--erp-focus) 12%, transparent); }
@media (max-width: 600px) { .flow-canvas { height: 480px; } }
</style>
