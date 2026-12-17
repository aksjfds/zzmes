<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { getApiErrorDetail } from '@/api/request'
import type { CustomerOrder } from '@/features/customer-orders'
import { operationName, queryProductEdition, queryProducts, type ProductEditionDetail, type ProductEditionKey, type ProductSummary } from '@/features/process-designer'
import { queryPreparationParts } from '../api/plans'
import type { PlanKind, PlanLineDraft, PreparationOptions } from '../domain/types'

const props = defineProps<{ kind: PlanKind; order?: CustomerOrder; prefill: boolean }>()
const line = defineModel<PlanLineDraft>({ required: true })
const orderItem = computed(() => props.order?.items.find(item => item.id === line.value.order_item_id))
const undelivered = computed(() => orderItem.value ? orderItem.value.quantity - orderItem.value.delivered_quantity : 0)
const products = ref<ProductSummary[]>([])
const total = ref(0)
const page = ref(1)
const keyword = ref('')
const productError = ref('')
const loading = ref(false)
const parts = ref<ProductEditionDetail['bom_items']>([])
const options = ref<PreparationOptions>()
const optionError = ref('')
const first = computed(() => options.value?.data.find(item => item.first_node_code === line.value.first_node_code))
const entries = computed(() => first.value?.entry_points ?? [])
let request = 0

function identity(item: ProductEditionKey) {
  return JSON.stringify([item.product_code, item.version, item.edition])
}
const selected = computed(() => line.value.design && identity(line.value.design))
const choices = computed(() => {
  const items: { key: string; item: ProductEditionKey; label: string }[] = products.value.map(item => ({ key: identity(item), item, label: `${item.product_code} · ${item.product_name} · ${item.version} / ${item.edition}` }))
  const current = line.value.design
  if (current && !items.some(item => item.key === selected.value)) {
    items.unshift({ key: identity(current), label: `${current.product_code} · ${current.version} / ${current.edition}`, item: current })
  }
  return items
})

async function search(term: string, target = 1, matchOrder = false): Promise<void> {
  const token = ++request
  loading.value = true
  keyword.value = term
  productError.value = ''
  try {
    const result = await queryProducts(target, 50, term, matchOrder ? props.order?.customer_code : undefined, true)
    if (token !== request) return
    if (matchOrder) {
      const matches = result.items.filter(product => product.customer_codes.some(mapping =>
        mapping.customer_code === props.order?.customer_code && mapping.customer_product_code === term))
      if (!matches.length || result.total > result.items.length) return search('')
      products.value = matches
      total.value = matches.length
      page.value = 1
      if (matches.length === 1 && matches[0] && !line.value.design) choose(identity(matches[0]))
      return
    }
    products.value = target === 1 ? result.items : [...products.value, ...result.items]
    total.value = result.total
    page.value = target
  } catch (cause) {
    if (token === request) productError.value = getApiErrorDetail(cause)?.message || '工程版号读取失败'
  } finally {
    if (token === request) loading.value = false
  }
}

function resetEntry() {
  line.value.entry_node_code = undefined
  line.value.qc_node_code = undefined
}

function resetFirst() {
  line.value.first_node_code = undefined
  resetEntry()
}

function resetPart() {
  line.value.part_code = undefined
  resetFirst()
}

function choose(key: string) {
  const choice = choices.value.find(item => item.key === key)
  if (!choice) return
  const { product_code, version, edition } = choice.item
  line.value.design = { product_code, version, edition }
  resetPart()
}

watch([selected, () => line.value.item_kind], async (_, __, invalidate) => {
  parts.value = []
  const design = line.value.design
  if (!design || line.value.item_kind !== 'part') return
  let active = true
  invalidate(() => { active = false })
  try {
    const result = await queryProductEdition(design)
    if (active) parts.value = result.bom_items
  } catch (cause) {
    if (active) optionError.value = getApiErrorDetail(cause)?.message || '配件读取失败'
  }
}, { immediate: true })

watch([selected, () => line.value.part_code], async (_, __, invalidate) => {
  options.value = undefined
  optionError.value = ''
  const { design, part_code } = line.value
  if (!design || !part_code) return
  let active = true
  invalidate(() => { active = false })
  try {
    const result = await queryPreparationParts(design, part_code)
    if (!active) return
    options.value = result
    if (!result.data.length) optionError.value = '该配件暂无备料首工序'
  } catch (cause) {
    if (active) optionError.value = getApiErrorDetail(cause)?.message || '备料路线读取失败'
  }
}, { immediate: true })

watch(() => line.value.order_item_id, (id, previous) => {
  if (props.kind !== 'production' || !id || (previous === undefined && line.value.design)) return
  line.value.design = undefined
  products.value = []
  total.value = 0
  line.value.quantity = props.prefill && undelivered.value > 0 ? undelivered.value : undefined
  if (orderItem.value) void search(orderItem.value.customer_product_code, 1, true)
}, { immediate: true })
onBeforeUnmount(() => { request++ })
</script>

<template>
  <div class="plan-fields" :class="kind">
    <ElFormItem v-if="props.kind === 'production'" label="订单明细 · 客编" required>
      <ElSelect v-model="line.order_item_id" filterable placeholder="选择订单明细">
        <ElOption v-for="(item, index) in order?.items" :key="item.id" :value="item.id"
          :label="`${index + 1} · ${item.customer_product_code}`">
          {{ index + 1 }} · {{ item.customer_product_code }}　{{ item.quantity }} 件 {{ item.note }}
        </ElOption>
      </ElSelect>
    </ElFormItem>
    <ElFormItem class="product" label="厂编 / 版本 / 版号" required>
      <ElSelect :model-value="selected" filterable remote :remote-method="search" :loading="loading"
        placeholder="厂编、客编或品名" :disabled="kind === 'production' && !orderItem" @change="choose" @visible-change="(open: boolean) => open && !products.length && !loading && search('')">
        <ElOption v-for="choice in choices" :key="choice.key" :label="choice.label" :value="choice.key" />
        <template v-if="products.length < total" #footer>
          <ElButton v-if="page < 100" link :loading="loading" @click="search(keyword, page + 1)">加载更多</ElButton>
          <span v-else>请缩小搜索范围</span>
        </template>
      </ElSelect>
    </ElFormItem>
    <ElFormItem label="计划数（件）" required>
      <ElInputNumber v-model="line.quantity" :controls="false" placeholder="输入数量" :min="1"
        :disabled="kind === 'production' && !orderItem" :max="Number.MAX_SAFE_INTEGER" :precision="0" />
    </ElFormItem>
    <div v-if="orderItem" class="order-amounts">
      <span>订单数 <b>{{ orderItem.quantity.toLocaleString('zh-CN') }}</b></span>
      <span>已交货 <b>{{ orderItem.delivered_quantity.toLocaleString('zh-CN') }}</b></span>
      <span>未交货 <b>{{ undelivered.toLocaleString('zh-CN') }}</b></span>
      <ElButton v-if="undelivered && line.quantity !== undelivered" link type="primary"
        @click="line.quantity = undelivered">填入未交数</ElButton>
      <span v-if="prefill && line.quantity === undelivered" class="quantity-hint">按未交数填入，未扣除已有计划</span>
      <span v-if="orderItem.note" class="line-note">{{ orderItem.note }}</span>
    </div>
    <ElFormItem v-if="kind === 'stocking'" label="备料对象">
      <ElRadioGroup v-model="line.item_kind" @change="resetPart">
        <ElRadioButton value="finished">成品</ElRadioButton><ElRadioButton value="part">配件</ElRadioButton>
      </ElRadioGroup>
    </ElFormItem>
    <template v-if="line.item_kind === 'part'">
      <ElFormItem label="配件" required>
        <ElSelect v-model="line.part_code" :disabled="!line.design" filterable @change="resetFirst">
          <ElOption v-for="part in parts" :key="part.part_code" :value="part.part_code" :label="`${part.part_code} · ${part.part_name}`" />
        </ElSelect>
      </ElFormItem>
      <ElFormItem label="首工序" required>
        <ElSelect v-model="line.first_node_code" :disabled="!line.part_code" @change="resetEntry">
          <ElOption v-for="(item, index) in options?.data" :key="item.first_node_code" :value="item.first_node_code"
            :label="`${index + 1} · ${operationName(item.operation_node_code)}`" />
        </ElSelect>
      </ElFormItem>
      <ElFormItem v-if="entries.length" label="质检入库路径" required>
        <ElSelect v-model="line.entry_node_code">
          <ElOption v-for="(entry, index) in entries" :key="entry.entry_node_code" :value="entry.entry_node_code"
            :label="`${index + 1} · ${operationName(entry.operation_node_code)} → 入库`" />
        </ElSelect>
      </ElFormItem>
      <ElFormItem v-else-if="first" label="独立备料质检" required>
        <ElSelect v-model="line.qc_node_code">
          <ElOption v-for="code in options?.qc_options" :key="code" :value="code" :label="operationName(code)" />
        </ElSelect>
      </ElFormItem>
    </template>
  </div>
  <ElAlert v-if="productError || optionError" type="error" :title="productError || optionError" :closable="false" />
</template>

<style scoped>
.plan-fields { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.6fr) 150px; gap: 14px 16px; }
.plan-fields :deep(.el-form-item) { margin: 0; min-width: 0; }
.plan-fields :deep(.el-input-number) { width: 100%; }
.stocking { grid-template-columns: minmax(0, 1.6fr) minmax(160px, 1fr) minmax(160px, 1fr); }
.order-amounts { grid-column: 1 / -1; display: flex; align-items: center; flex-wrap: wrap; gap: 6px 22px; font-size: 13px; color: var(--erp-text-secondary); }
.order-amounts b { color: var(--erp-text); margin-left: 4px; font-variant-numeric: tabular-nums; }
.quantity-hint { font-size: 12px; color: var(--erp-text-muted); }
.line-note { flex-basis: 100%; overflow-wrap: anywhere; }
@media (max-width: 760px) {
  .plan-fields { grid-template-columns: minmax(0, 1fr) minmax(130px, .7fr); }
  .plan-fields .product { grid-column: 1 / -1; grid-row: 1; }
  .production .product { grid-row: 2; }
}
@media (max-width: 500px) {
  .plan-fields { grid-template-columns: minmax(0, 1fr); }
  .order-amounts { column-gap: 12px; }
}
</style>
