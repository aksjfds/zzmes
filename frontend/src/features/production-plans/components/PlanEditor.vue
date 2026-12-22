<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { DialogSection, DialogSummary, DialogFieldGrid, DialogDetailList, ComplexFormDialog } from '@/shared/dialog'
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
const detailList = ref<{ lineLabel: (key: number) => string }>()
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
  sum + (Number.isSafeInteger(line.quantity) && (line.quantity ?? 0) > 0 ? BigInt(line.quantity ?? 0) : 0n), 0n).toLocaleString('zh-CN'))

function revealLine(key: number) {
  void nextTick(() => details.value?.querySelector(`[data-line="${key}"]`)?.scrollIntoView({ block: 'nearest' }))
}

function addLine() {
  clearError()
  lines.value.push(draft())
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
      const issue = kind === 'production' && !line.order_item_id ? '请选择订单明细'
        : !line.design ? '请选择已发布产品'
        : quantityIssue('计划数', line.quantity)
          || (!line.part_code ? '请选择配件' : !line.first_node_code ? '请选择首工序' : '请选择质检或入库路径')
      error.value = warnInput((detailList.value?.lineLabel(line.key) ?? '') + issue)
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
  <ComplexFormDialog v-model="visible" :title="title" @closed="emit('close')" size="complex" :busy="saving">
    <ElForm label-position="top" :disabled="saving || !ready" @submit.prevent="save">
      <DialogSection title="计划资料">
        <DialogSummary v-if="order" :items="{ 客户: order.customer_name, 客户单号: order.no, 交货日期: order.delivery_date }" />
        <ElAlert v-if="order && !ready" type="warning" :closable="false"
          :title="`订单状态为「${orderStatusLabels[order.status]}」，无法保存生产计划`" />
        <DialogFieldGrid>
          <ElFormItem label="计划号">
            <ElInput v-model="no" :disabled="!!plan" maxlength="200" placeholder="留空自动生成" />
          </ElFormItem>
          <ElFormItem label="备注"><ElInput v-model="note" maxlength="1000" placeholder="选填" clearable /></ElFormItem>
        </DialogFieldGrid>
      </DialogSection>
      <DialogSection title="计划明细">
        <template #actions>
          <ElButton link type="primary" :disabled="lines.length >= 200" @click="addLine">添加明细</ElButton>
        </template>
        <div ref="details" @change="clearError">
          <DialogDetailList ref="detailList" :lines="lines" :invalid-key="invalidKey" :removable="lines.length > 1"
            @remove="lines.splice($event, 1); clearError()" v-slot="{ line, index }">
            <PlanLineEditor :model-value="line" @update:model-value="lines[index] = $event"
              :kind="kind" :order="order" :prefill="!plan && index === 0" />
          </DialogDetailList>
        </div>
      </DialogSection>
    </ElForm>
    <template #leading>
      <ElAlert v-if="error" type="error" :title="error" :closable="false" class="save-error" />
      <div class="total">{{ lines.length }} 条明细 · 合计 <strong>{{ total }}</strong> 件</div>
    </template>
    <template #footer>
      <ElButton type="primary" :loading="saving" :disabled="!ready" @click="save">{{ plan ? '保存修改' : '保存草稿' }}</ElButton>
    </template>
  </ComplexFormDialog>
</template>

<style scoped>
.total { align-self: center; margin-right: auto; color: var(--erp-text-secondary); font-size: 14px; }
.total strong { font-size: 18px; color: var(--erp-primary); font-variant-numeric: tabular-nums; }
.save-error { text-align: left; flex-basis: 100%; }
@media (max-width: 640px) {
  .total { flex-basis: 100%; text-align: left; }
}
</style>
