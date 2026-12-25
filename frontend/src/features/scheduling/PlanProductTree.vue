<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { useRefreshCooldown } from '@/shared/layout/useRefreshCooldown'
import { PlanActionButton } from '@/features/production-ui'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { errorMessage, showActionError } from '@/shared/feedback/actionMessage'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/app/stores/auth'
import { PLAN_PERMISSIONS } from '@/app/permission/constants'
import AppIcon from '@/shared/icons/AppIcon.vue'
import { useCommand } from '@/shared/api/command'
import { queryProductionProgress, type BoardItem, type BoardPlan, type ProgressTask } from '@/features/planning'
import { quantityPercentage, materialRoutes, type MaterialRoute } from './progressPresentation'
import MaterialRouteProgress from './MaterialRouteProgress.vue'

const props = defineProps<{ product: BoardItem; plan: BoardPlan; expanded: boolean }>()
const emit = defineEmits<{ toggle: []; saved: [revision: number] }>()
const details = ref<MaterialRoute[]>([])
const orders = computed(() => details.value.flatMap(material => material.steps.flatMap(step => step.task ? [step.task] : [])))
const auth = useAuthStore()
const editing = ref(false), saving = ref(false), draftDates = ref<Record<number, string | null>>({})
const submit = useCommand()
let active = true
const routeLoading = ref(false), routeError = ref('')
let loadedProduct: BoardItem | undefined
let request: { product: BoardItem; controller: AbortController; done: Promise<boolean> } | undefined
const showSchedule = computed(() => !auth.user?.department_code && auth.hasPermission(PLAN_PERMISSIONS.schedule) && props.plan.status === 'published')
const canSchedule = computed(() => showSchedule.value && !props.product.frozen)
onBeforeUnmount(() => { active = false; request?.controller.abort() })

function loadRoutes() {
  const product = props.product
  if (loadedProduct === product) return Promise.resolve(true)
  if (request?.product === product) return request.done
  request?.controller.abort()
  const controller = new AbortController()
  routeLoading.value = true; routeError.value = ''
  const done = queryProductionProgress('production', { plan_no: props.plan.no, item_id: product.id }, undefined, controller.signal)
    .then(({ data }) => {
      if (!active || controller.signal.aborted) return false
      const plan = data[0]
      const current = plan?.items.find(item => item.id === product.id)
      if (!current || plan?.revision !== props.plan.revision) throw new Error('路线已变更，请刷新生产进度')
      details.value = materialRoutes(current)
      loadedProduct = product
      return true
    })
    .catch(cause => {
      if (active && !controller.signal.aborted) routeError.value = errorMessage(cause, '生产路线加载失败')
      return false
    })
    .finally(() => {
      if (request?.controller !== controller) return
      request = undefined
      routeLoading.value = false
    })
  request = { product, controller, done }
  return done
}

watch(() => [props.expanded, props.product] as const, ([expanded]) => {
  if (expanded) void loadRoutes()
}, { immediate: true })

async function startScheduling() {
  if (!canSchedule.value || saving.value || editing.value) return
  if (!props.expanded) emit('toggle')
  if (!await loadRoutes() || !canSchedule.value || !orders.value.length || editing.value) return
  draftDates.value = Object.fromEntries(orders.value.map(task => [task.id, task.due_date]))
  editing.value = true
}
defineExpose({ startScheduling })

function changeDate(id: number, date: string | null) {
  if (!editing.value || saving.value || !canSchedule.value) return
  const index = orders.value.findIndex(task => task.id === id)
  const selected = orders.value[index]
  if (!selected) return
  draftDates.value[id] = date
  if (date === null) return
  for (const task of orders.value.slice(index + 1)) {
    if (task.item_code === selected.item_code) draftDates.value[task.id] = date
  }
}
async function saveSchedule() {
  if (!editing.value || saving.value || !canSchedule.value) return
  saving.value = true
  try {
    const dates = orders.value.map(task => ({ task_id: task.id, due_date: draftDates.value[task.id] ?? null }))
    type Result = { data: { revision: number; tasks: Pick<ProgressTask, 'id' | 'due_date'>[] } }
    const { data } = await submit<Result>('put', '/operation-tasks/product-schedule',
      { expected_revision: props.plan.revision, dates }, { task_id: dates[0]!.task_id })
    if (!active) return
    const updates = new Map(data.tasks.map(task => [task.id, task.due_date]))
    for (const task of orders.value) task.due_date = updates.get(task.id) ?? null
    ElMessage.success('排产日期已保存')
    emit('saved', data.revision)
    editing.value = false
  } catch (cause) {
    if (active) showActionError(cause, '排产保存失败')
  } finally { if (active) saving.value = false }
}
const percentage = computed(() => quantityPercentage(props.product.completed_quantity, props.product.quantity))
const regionId = computed(() => `product-route-${props.product.id}`)
const status = computed(() => props.plan.status === 'completed' ? '已完成' : props.product.frozen ? '已冻结' : '已发布')

const refreshCooldown = useRefreshCooldown()
</script>

<template>
  <article class="product-tree progress-tree-surface card-motion" :class="{ 'is-expanded': expanded }">
    <header class="product-heading">
      <ElProgress class="progress-tree-fill" :percentage="percentage" :stroke-width="80" :show-text="false" color="var(--erp-success-soft)" aria-hidden="true" />
      <h3><button type="button" class="product-toggle" :aria-expanded="expanded" :aria-controls="regionId" :aria-label="`${formatFactoryCode(product)} ${product.product_name}，成品入库${product.completed_quantity}件，目标${product.quantity}件，进度${percentage}%`" @click="$emit('toggle')"><AppIcon name="arrow" class="toggle-icon" /><span class="product-identity"><strong>{{ formatFactoryCode(product) }} · {{ product.product_name }}</strong><span>订单数 {{ product.order_quantity }}<span class="meta-divider">/</span>计划数 {{ product.quantity }}<span class="meta-divider">·</span>{{ product.materials.length }} 项物料<span class="meta-divider">·</span><span class="completed-quantity">成品入库 {{ product.completed_quantity }} / {{ product.quantity }}</span></span></span></button></h3>
      <PlanActionButton v-if="showSchedule" :frozen="product.frozen" :plain="!editing" :loading="saving || routeLoading" @click="editing ? saveSchedule() : startScheduling()">{{ editing ? '保存' : '排产' }}</PlanActionButton>
      <ElTag class="plan-status" :type="product.frozen ? 'primary' : 'info'" effect="plain">{{ status }}</ElTag>
    </header>
    <div v-if="expanded" :id="regionId" v-loading="routeLoading" class="product-routes" role="region" :aria-label="`${formatFactoryCode(product)} ${product.product_name}生产路线`">
      <ElAlert v-if="routeError" :title="routeError" type="error" :closable="false" />
      <RefreshButton v-if="routeError" link :cooldown="refreshCooldown" @refresh="loadRoutes" />
      <MaterialRouteProgress v-for="material in details" :key="material.code" :material="material" :editing="editing && canSchedule" :saving="saving" :dates="draftDates" @date-changed="changeDate" />
      <ElEmpty v-if="!routeLoading && !routeError && !details.length" description="暂无路线节点" :image-size="56" />
    </div>
  </article>
</template>

<style scoped>
.product-tree.is-expanded { border-color: var(--erp-border-strong); }
.product-heading { position: relative; isolation: isolate; overflow: hidden; border-radius: 11px; display: grid; grid-template-columns: minmax(0, 1fr) auto auto; align-items: center; gap: 24px; padding: 16px 20px; min-width: 0; }
.is-expanded .product-heading { border-radius: 11px 11px 0 0; }
h3 { min-width: 0; margin: 0; }
.product-toggle { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 48px; padding: 4px; border: 0; border-radius: 8px; color: var(--erp-text); background: transparent; text-align: left; font: inherit; cursor: pointer; }
.toggle-icon { color: var(--erp-primary); transition: transform 150ms ease-out; }.is-expanded .toggle-icon { transform: rotate(90deg); }
.product-identity { display: grid; gap: 6px; min-width: 0; }.product-identity > strong { font-size: 16px; line-height: 1.5; font-weight: 600; overflow-wrap: anywhere; }.product-identity > span { font-size: 12px; line-height: 1.5; color: var(--erp-text-secondary); font-weight: 400; font-variant-numeric: tabular-nums; }.meta-divider { margin: 0 8px; color: var(--erp-text-muted); }
.completed-quantity { color: var(--erp-success-strong); font-weight: 600; overflow-wrap: anywhere; }
.product-routes { min-width: 0; border-top: 1px solid var(--erp-border); padding: 4px 0; background: var(--erp-surface-muted); border-radius: 0 0 12px 12px; }
@media (max-width: 900px) { .product-heading { gap: 12px; padding: 12px 16px; } }
@media (max-width: 520px) { .product-heading { grid-template-columns: minmax(0, 1fr) auto; padding: 12px; }.plan-status { grid-column: 1 / -1; justify-self: start; margin-left: 28px; }.product-toggle { gap: 8px; }.meta-divider { margin: 0 4px; } }
@media (prefers-reduced-motion: reduce) { .toggle-icon { transition: none; } }
</style>
<style scoped src="./progressTree.css"></style>
