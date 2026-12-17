<script setup lang="ts">
import { computed } from 'vue'
import ScheduleDateInput from './ScheduleDateInput.vue'
import { stepProgress, type MaterialRoute } from '../domain/progressPresentation'

const props = defineProps<{ material: MaterialRoute; editing?: boolean; saving?: boolean; dates: Record<number, string | null> }>()
const emit = defineEmits<{ dateChanged: [id: number, date: string | null] }>()
const nodes = computed(() => props.material.steps.map((order, index, orders) => ({
  order,
  progress: stepProgress(order),
  label: order.name,
  directNext: !!orders[index + 1] && order.next.includes(orders[index + 1]!.key),
  branchCount: order.next.length,
})))
</script>

<template>
  <section class="material-route" :aria-label="material.name">
    <div class="material-heading"><span class="tree-branch" aria-hidden="true"></span><div><h4>{{ material.name }}</h4><span class="material-target">目标 {{ material.target }}</span></div></div>
    <div class="route-strip" tabindex="0" role="group" :aria-label="`${material.name}完整路线，可横向滚动`">
      <ol class="route-nodes">
        <li v-for="(node, index) in nodes" :key="node.order.key" class="route-step">
          <div class="route-node card-motion" tabindex="0" :class="`is-${node.progress.tone}`" :aria-label="`${node.label}，${node.progress.status}，${node.progress.label}${node.progress.quantity}，目标${node.order.target}，进度${node.progress.percentage}%`">
            <ElProgress class="node-progress" :percentage="node.progress.percentage" :show-text="false" :stroke-width="72" :color="node.progress.tone === 'complete' ? 'var(--erp-success-soft)' : 'var(--erp-primary-soft)'" aria-hidden="true" /><span class="node-heading"><span class="node-name">{{ node.label }}</span><span v-if="node.branchCount > 1" class="branch-count">{{ node.branchCount }}路</span></span>
            <span class="node-quantity"><span>{{ node.progress.label }}</span><strong>{{ node.progress.quantity }}</strong><span>/ {{ node.order.target }}</span></span>
            <div v-if="node.order.task" class="node-schedule"><ScheduleDateInput v-if="editing" :model-value="dates[node.order.task.id] ?? null" :disabled="saving" @update:model-value="emit('dateChanged', node.order.task.id, $event)" /><span v-else>{{ node.order.task.due_date || '未安排' }}</span></div>
          </div>
          <span v-if="index < nodes.length - 1" class="route-connector" :class="{ 'is-direct': node.directNext }" aria-hidden="true"><svg v-if="node.directNext" viewBox="0 0 24 16" fill="none"><path d="M1 8h20m-5-5 5 5-5 5" /></svg><span v-else>·</span></span>
        </li>
      </ol>
    </div>
  </section>
</template>

<style scoped>
.material-route { display: grid; grid-template-columns: 180px minmax(0, 1fr); align-items: center; min-width: 0; width: 100%; box-sizing: border-box; padding: 8px 16px 8px 0; }
.material-route + .material-route { border-top: 1px solid var(--erp-border); }
.material-heading { display: flex; align-items: center; gap: 12px; min-width: 0; padding: 12px 16px 12px 20px; }
.tree-branch { align-self: stretch; width: 12px; flex-shrink: 0; border-left: 1px solid var(--erp-border-strong); position: relative; }
.tree-branch::after { content: ''; position: absolute; top: 18px; width: 12px; border-top: 1px solid var(--erp-border-strong); }
h4 { margin: 0 0 4px; color: var(--erp-text); font-size: 14px; line-height: 1.5; font-weight: 600; overflow-wrap: anywhere; }
.material-target { color: var(--erp-text-muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.route-strip { overflow-x: auto; min-width: 0; padding: 4px 2px 8px; margin: 4px; scrollbar-width: none; border-radius: 8px; }
.route-strip::-webkit-scrollbar { display: none; }
.route-nodes { display: flex; align-items: center; width: max-content; min-width: 100%; margin: 0; padding: 0; list-style: none; }
.route-step { display: flex; align-items: center; flex: 1 0 auto; min-width: 0; }
.route-node { position: relative; isolation: isolate; overflow: hidden; display: grid; grid-template-columns: minmax(100px, 1fr) auto; grid-template-areas: "heading schedule" "quantity schedule"; align-items: center; gap: 8px 16px; flex: 1 0 auto; width: max-content; min-width: clamp(308px, 26vw, 368px); box-sizing: border-box; padding: 10px 12px; text-align: left; color: var(--erp-text-secondary); background: var(--erp-surface); border: 1px solid var(--erp-border); border-radius: 8px; cursor: pointer; font: inherit; box-shadow: var(--erp-shadow-sm); }
.route-node.is-active { border-color: var(--erp-primary); }
.route-node.is-complete { border-color: var(--erp-success); }
.node-schedule { grid-area: schedule; justify-self: end; font-size: 12px; }
.node-heading { grid-area: heading; display: flex; align-items: center; gap: 8px; }
.node-progress { position: absolute; inset: 0; pointer-events: none; z-index: -1; }
.node-progress :deep(.el-progress-bar), .node-progress :deep(.el-progress-bar__outer) { height: 100% !important; }
.node-progress :deep(.el-progress-bar__outer) { background: transparent; border-radius: 0; }
.node-progress :deep(.el-progress-bar__inner) { border-radius: 0; transition: width 150ms ease-out, background-color 150ms ease-out; }
.node-name { font-size: 14px; font-weight: 600; white-space: nowrap; color: var(--erp-text); }
.branch-count { font-size: 12px; color: var(--erp-primary); white-space: nowrap; }
.node-quantity { grid-area: quantity; display: flex; align-items: baseline; gap: 4px; font-size: 12px; line-height: 1.5; white-space: nowrap; font-variant-numeric: tabular-nums; }
.node-quantity strong { font-size: 14px; color: var(--erp-text); font-weight: 700; }
.is-complete .node-quantity strong { color: var(--erp-success-strong); }
.route-connector { display: flex; align-items: center; justify-content: center; width: 24px; flex-shrink: 0; color: var(--erp-text-muted); }
.route-connector svg { width: 22px; height: 16px; stroke: var(--erp-border-strong); stroke-width: 1.5; }
@media (max-width: 900px) { .material-route { grid-template-columns: 140px minmax(0, 1fr); }.material-heading { padding-left: 12px; gap: 8px; } }
@media (max-width: 520px) { .material-route { grid-template-columns: 108px minmax(0, 1fr); padding-right: 8px; }.material-heading { padding-left: 8px; padding-right: 8px; }.tree-branch { display: none; } }
@media (prefers-reduced-motion: reduce) { .node-progress :deep(.el-progress-bar__inner) { transition: none; } }
</style>
