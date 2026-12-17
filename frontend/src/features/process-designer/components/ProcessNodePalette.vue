<script setup lang="ts">
import {
  PROCESS_FLOW_FONT_FAMILY, PROCESS_FLOW_FONT_SIZE, PROCESS_FLOW_ICON_WIDTH, PROCESS_FLOW_LABEL_PADDING,
  PROCESS_FLOW_LABEL_WEIGHT, PROCESS_FLOW_NODE_HEIGHT, processDepartmentColors, processNodeColors,
} from '@/shared/process-flow/appearance'
import type { ProductionOperation } from '@/features/production-departments'
import { processDepartmentLabel } from '../composables/processDepartmentNodes'
import { departmentShortcutKey } from '../domain/productRoute'
import type { BomItem } from '../domain/types'

defineProps<{ bomItems: BomItem[]; departmentNodes: ProductionOperation[]; placedPartCodes: string[]; loading?: boolean }>()
const nodeMetrics = {
  '--node-font-family': PROCESS_FLOW_FONT_FAMILY,
  '--node-font-size': `${PROCESS_FLOW_FONT_SIZE}px`,
  '--node-label-weight': PROCESS_FLOW_LABEL_WEIGHT,
  '--node-height': `${PROCESS_FLOW_NODE_HEIGHT}px`,
  '--node-icon-width': `${PROCESS_FLOW_ICON_WIDTH}px`,
  '--node-label-padding': `${PROCESS_FLOW_LABEL_PADDING}px`,
}
const emit = defineEmits<{
  dragPart: [part: BomItem]; addPart: [part: BomItem]
  dragDepartment: [department: ProductionOperation]; addDepartment: [department: ProductionOperation]
}>()
let pointerType = 'mouse'
function shortcutTitle(department: ProductionOperation) {
  const key = departmentShortcutKey(department)
  return key ? `选中节点后按 ${key} 接续${processDepartmentLabel(department)}` : undefined
}
function startPointer(event: PointerEvent, drag: () => void) {
  pointerType = event.pointerType
  if (pointerType === 'mouse') drag()
}
function addOnTap(event: MouseEvent, add: () => void) {
  if (pointerType !== 'mouse' || event.detail === 0) add()
}
</script>

<template>
  <aside class="palette" aria-label="节点库" :style="nodeMetrics">
    <section class="palette-group">
      <h4>配件 <span>{{ bomItems.length }}</span></h4>
      <div class="palette-nodes">
        <button v-for="(part, index) in bomItems" :key="part.part_code" type="button" class="palette-node" :style="{ backgroundColor: processNodeColors.part.fill }" :disabled="!part.part_code || placedPartCodes.includes(part.part_code)" @pointerdown="startPointer($event, () => emit('dragPart', part))" @click="addOnTap($event, () => emit('addPart', part))">
          <span class="palette-node-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24"><text x="12" y="12" text-anchor="middle" dominant-baseline="central">{{ index + 1 }}</text></svg>
          </span>
          <span class="palette-node-label">{{ part.part_name }}</span>
        </button>
        <p v-if="!bomItems.length">暂无 BOM 配件</p>
      </div>
    </section>
    <section class="palette-group">
      <h4>工序 <span>{{ departmentNodes.length }}</span></h4>
      <div class="palette-nodes">
        <p v-if="loading">加载工序中…</p>
        <button v-for="department in departmentNodes" :key="department.code" type="button" class="palette-node" :title="shortcutTitle(department)" :style="{ backgroundColor: processDepartmentColors(department.code).fill }" @pointerdown="startPointer($event, () => emit('dragDepartment', department))" @click="addOnTap($event, () => emit('addDepartment', department))">
          <span class="palette-node-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24"><text x="12" y="12" text-anchor="middle" dominant-baseline="central">{{ departmentShortcutKey(department) }}</text></svg>
          </span>
          <span class="palette-node-label">{{ processDepartmentLabel(department) }}</span>
        </button>
      </div>
    </section>
  </aside>
</template>

<style scoped>
.palette { display: grid; gap: 8px; }
.palette-group { display: grid; grid-template-columns: 56px minmax(0, 1fr); gap: 8px; align-items: center; }
.palette-nodes { display: flex; align-items: center; gap: 8px; padding: 2px 2px 4px; overflow-x: auto; scrollbar-width: thin; }
h4 { margin: 0; font-size: 14px; }
h4 > span { color: var(--erp-text-muted); font-size: 12px; font-weight: 400; }
p { margin: 0; color: var(--erp-text-secondary); font-size: 12px; }
.palette-node { display: inline-grid; grid-template-columns: var(--node-icon-width) auto; flex: none; min-height: var(--node-height); padding: 0; border: 1px solid #999; border-radius: 5px; color: #333; font: var(--node-label-weight) var(--node-font-size) / 1.25 var(--node-font-family); white-space: nowrap; cursor: grab; overflow: hidden; }
.palette-node-icon, .palette-node-label { display: grid; place-items: center; }
.palette-node-icon { background: rgb(0 0 0 / 5%); box-shadow: inset -1px 0 rgb(0 0 0 / 10%); }
.palette-node-icon svg { width: 24px; height: 24px; fill: currentColor; font-weight: 600; pointer-events: none; }
.palette-node-label { padding-inline: var(--node-label-padding); }
.palette-node:not(:disabled):is(:hover, :focus-visible) { border-color: #ff7f0e; }
.palette-node:disabled { opacity: .55; cursor: default; }
@media (pointer: coarse) { .palette-node { min-height: 44px; } }
</style>
