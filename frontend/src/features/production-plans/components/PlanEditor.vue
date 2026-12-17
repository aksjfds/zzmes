<script setup lang="ts">
import { FormDialog } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { computed, nextTick, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/api/request'
import { getOrder, orderStatusLabels, type CustomerOrder } from '@/features/customer-orders'
import { usePlanCommands } from '../api/plans'
import type { PlanItem, PlanItemInput, PlanLineDraft, ProductionPlan } from '../domain/types'
import PlanLineEditor from './PlanLineEditor.vue'

const props = defineProps<{ plan?: ProductionPlan; order?: CustomerOrder }>()
const emit = defineEmits<{ saved: []; close: [] }>()
const commands = usePlanCommands()
const kind = props.plan?.kind ?? (props.order ? 'production' : 'stocking')
const visible = ref(true)
const title = (props.plan ? '编辑' : '创建') + (kind === 'production' ? '生产计划' : '备料计划')
const order = ref(props.order)
const details = ref<HTMLElement>()
const invalidKey = ref<number>()
const no = ref(props.plan?.no ?? '')
const note = ref(props.plan?.note ?? '')
const error = ref('')
const saving = ref(false)
const ready = computed(() => kind === 'stocking' || (order.value && order.value.status === 'published'))
let nextKey = 0

function draft(item?: PlanItem): PlanLineDraft {
  const part = item && 'item_kind' in item && item.item_kind === 'part' ? item : undefined
  const single = !item && order.value?.items.length === 1 ? order.value.items[0] : undefined
  return {
    key: ++nextKey, quantity: item?.quantity ?? (kind === 'stocking' ? 1 : undefined),
    design: item && { product_code: item.product_code, version: item.version, edition: item.edition },
    order_item_id: item && 'order_item_id' in item ? item.order_item_id : single?.id,
    item_kind: part ? 'part' : 'finished',
    part_code: part?.part_code, first_node_code: part?.first_node_code,
    qc_node_code: part?.qc_node_code ?? undefined, entry_node_code: part?.entry_node_code ?? undefined,
  }
}

const lines = ref(props.plan?.items.map(draft) ?? [draft()])

const total = computed(() => lines.value.reduce((sum, line) =>
  sum + (Number.isSafeInteger(line.quantity) ? BigInt(line.quantity ?? 0) : 0n), 0n).toLocaleString('zh-CN'))

function revealLine(key: number) {
  void nextTick(() => details.value?.querySelector(`[data-line="${key}"]`)?.scrollIntoView({ block: 'nearest' }))
}

function addLine() {
  const line = draft()
  lines.value.push(line)
  revealLine(line.key)
}

function clearError() {
  if (!ready.value) return
  invalidKey.value = undefined
  error.value = ''
}

function toInput(line: PlanLineDraft): PlanItemInput | undefined {
  const { design, quantity, order_item_id, item_kind, part_code, first_node_code, entry_node_code, qc_node_code } = line
  if (!design || !quantity || !Number.isSafeInteger(quantity) || quantity <= 0) return
  if (kind === 'production') {
    if (!order_item_id) return
    return { ...design, quantity, order_item_id }
  }
  if (item_kind === 'finished') return { ...design, quantity, item_kind }
  if (!part_code || !first_node_code || Boolean(entry_node_code) === Boolean(qc_node_code)) return
  return { ...design, quantity, item_kind, part_code, first_node_code,
    qc_node_code: qc_node_code ?? null, entry_node_code: entry_node_code ?? null }
}

async function save() {
  if (saving.value || !visible.value || !ready.value) return
  const items: PlanItemInput[] = []
  for (const line of lines.value) {
    const input = toInput(line)
    if (!input) {
      invalidKey.value = line.key
      const missing = kind === 'production' && !line.order_item_id ? '选择订单明细'
        : !line.design ? '选择已发布产品'
        : !line.quantity || line.quantity < 1 || !Number.isSafeInteger(line.quantity) ? '填写有效计划数'
        : '补全配件、首工序和质检入库路径'
      error.value = warnInput(`第 ${items.length + 1} 行请${missing}`)
      revealLine(line.key)
      return
    }
    items.push(input)
  }
  saving.value = true
  clearError()
  try {
    await commands.save(kind, { no: no.value.trim(), note: note.value.trim(), items, order_no: order.value?.no }, props.plan)
    ElMessage.success(kind === 'production' ? '生产计划草稿已保存' : '备料计划草稿已保存')
    emit('saved')
  } catch (cause) {
    error.value = showActionError(cause, '保存计划失败')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  if (!props.plan?.order_no) return
  try {
    order.value = await getOrder(props.plan.order_no)
  } catch (cause) {
    error.value = getApiErrorDetail(cause)?.message || '关联订单加载失败'
  }
})
</script>

<template>
  <FormDialog v-model="visible" :title="title" @closed="emit('close')" size="lg" :busy="saving">
    <ElForm label-position="top" :disabled="saving || !ready" @submit.prevent="save">
      <div v-if="order" class="order-summary">
        <div><span>客户</span><strong>{{ order.customer_name }}</strong></div>
        <div><span>客户单号</span><strong>{{ order.no }}</strong></div>
        <div><span>交货日期</span><strong>{{ order.delivery_date }}</strong></div>
      </div>
      <ElAlert v-if="order && !ready" type="warning" :closable="false"
        :title="`订单状态为「${orderStatusLabels[order.status]}」，无法保存生产计划`" />
      <div class="plan-meta">
        <ElFormItem label="计划号">
          <ElInput v-model="no" :disabled="!!plan" maxlength="200" placeholder="留空自动生成" />
        </ElFormItem>
        <ElFormItem label="备注">
          <ElInput v-model="note" maxlength="1000" placeholder="选填" clearable />
        </ElFormItem>
      </div>
      <div ref="details">
        <div class="line-heading">
          <strong>计划明细</strong>
          <ElButton plain type="primary" size="small" :disabled="lines.length >= 200" @click="addLine">添加明细</ElButton>
        </div>
        <section v-for="(line, index) in lines" :key="line.key" :data-line="line.key"
          class="plan-line" :class="{ invalid: invalidKey === line.key }" @change="clearError">
          <div v-if="lines.length > 1" class="line-heading line-index">
            <span>明细 {{ index + 1 }}</span>
            <ElButton link type="danger" @click="lines.splice(index, 1); clearError()">移除</ElButton>
          </div>
          <PlanLineEditor :model-value="line" @update:model-value="lines[index] = $event" :kind="kind" :order="order" :prefill="!plan && index === 0" />
        </section>
      </div>
    </ElForm>
    <template #leading>
      <ElAlert v-if="error" type="error" :title="error" :closable="false" class="save-error" />
      <div class="total">{{ lines.length }} 条明细 · 合计 <strong>{{ total }}</strong> 件</div>
    </template>
    <template #footer>
      <ElButton type="primary" :loading="saving" :disabled="!ready" @click="save">{{ plan ? '保存修改' : '保存草稿' }}</ElButton>
    </template>
  </FormDialog>
</template>

<style scoped>
.order-summary, .plan-meta { display: grid; gap: 12px 20px; }
.order-summary { grid-template-columns: 1.2fr 1fr 1fr; background: var(--erp-primary-soft); padding: 14px 18px; border-radius: 8px; margin-bottom: 18px; }
.order-summary span { display: block; font-size: 12px; color: var(--erp-text-secondary); margin-bottom: 4px; }
.order-summary strong { overflow-wrap: anywhere; }
.plan-meta { grid-template-columns: 1fr 2fr; }
.line-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.line-index { font-size: 13px; color: var(--erp-text-secondary); margin-bottom: 10px; }
.plan-line { margin-top: 12px; padding: 14px 16px; border: 1px solid var(--erp-border); border-radius: 8px; }
.plan-line.invalid { border-color: var(--erp-danger); }
.total { align-self: center; margin-right: auto; color: var(--erp-text-secondary); font-size: 14px; }
.total strong { font-size: 18px; color: var(--erp-primary); font-variant-numeric: tabular-nums; }
.save-error { text-align: left; flex-basis: 100%; }
@media (max-width: 640px) {
  .order-summary { grid-template-columns: 1fr 1fr; }
  .order-summary > :first-child { grid-column: 1 / -1; }
  .plan-meta { grid-template-columns: 1fr; gap: 0; }
  .total { flex-basis: 100%; text-align: left; }
}
</style>
