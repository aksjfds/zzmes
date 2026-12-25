<script setup lang="ts">
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { onBeforeUnmount, ref, watch } from 'vue'
import { getApiErrorDetail } from '@/shared/api/request'
import { queryReportPlanChoices, type ReportPlan, type ProductionScope } from './reports'

const props = defineProps<{ scope?: ProductionScope; initialPlanNo?: string }>()
const plans = defineModel<ReportPlan[]>({ required: true })
const kind = ref<ReportPlan['kind']>('production')
const keyword = ref(props.initialPlanNo ?? '')
const choices = ref<ReportPlan[]>([])
const cursor = ref<string | null>(null)
const error = ref('')
const loading = ref(false)
let controller: AbortController | undefined

function reset() {
  controller?.abort()
  loading.value = false
  cursor.value = null
  choices.value = []
  error.value = ''
}
watch([() => props.scope, keyword], reset)
onBeforeUnmount(reset)

function planKey(plan: ReportPlan) { return plan.kind + ':' + plan.plan_no }
function label(plan: ReportPlan) { return (plan.kind === 'production' ? '生产 · ' : '备料 · ') + plan.plan_no }
function add(plan: ReportPlan) {
  if (!plan.plan_no || plans.value.some(row => planKey(row) === planKey(plan))) return
  if (plans.value.length >= 200) { error.value = '最多选择 200 张计划'; return }
  plans.value = [...plans.value, plan]
  if (!props.scope) keyword.value = ''
}

async function search(more: boolean) {
  if (!props.scope || loading.value) return
  if (!more) reset()
  const request = new AbortController()
  controller = request
  loading.value = true
  error.value = ''
  try {
    const result = await queryReportPlanChoices(props.scope, keyword.value, cursor.value, request.signal)
    if (request.signal.aborted) return
    choices.value.push(...result.data)
    cursor.value = result.next_cursor
    if (!choices.value.length) error.value = '无匹配计划'
  } catch (cause) {
    if (!request.signal.aborted) error.value = getApiErrorDetail(cause)?.message || '计划选项加载失败'
  } finally {
    if (request === controller) loading.value = false
  }
}
</script>
<template>
  <SearchFilters class="plan-filters" :class="{ 'with-dates': $slots.filters }" aria-label="计划筛选">
    <slot name="filters"><span>计划筛选</span></slot>
    <ElSelect v-if="!scope" v-model="kind" aria-label="计划类型">
      <ElOption value="production" label="生产" />
      <ElOption value="stocking" label="备料" />
    </ElSelect>
    <ElInput v-model.trim="keyword" maxlength="200" :placeholder="scope ? '搜索计划号' : '完整计划号'" clearable
      @keyup.enter="scope ? search(false) : add({ kind, plan_no: keyword })" />
    <ElButton v-if="scope" :loading="loading" @click="search(false)">查找计划</ElButton>
    <ElButton v-else :disabled="!keyword" @click="add({ kind, plan_no: keyword })">加入筛选</ElButton>
    <ElText v-if="error" type="warning">{{ error }}</ElText>
  </SearchFilters>
  <div v-if="choices.length" class="selection choices">
    <ElButton v-for="item in choices" :key="planKey(item)" link @click="add(item)">＋ {{ label(item) }}</ElButton>
    <ElButton v-if="cursor" :loading="loading" link type="primary" @click="search(true)">更多计划</ElButton>
  </div>
  <div class="selection">
    <ElText v-if="!plans.length" type="info">未选计划时，查询和导出包含全部匹配计划。</ElText>
    <ElTag v-for="item in plans" :key="planKey(item)" closable @close="plans = plans.filter(plan => planKey(plan) !== planKey(item))">
      {{ label(item) }}
    </ElTag>
    <ElButton v-if="plans.length" link @click="plans = []">清空选择</ElButton>
  </div>
</template>
<style scoped>
.selection { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 12px 0; }
.choices { max-height: 170px; overflow: auto; }
.with-dates { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr) auto; }
.with-dates :deep(.el-date-editor) { width: 100%; }
@media (max-width: 650px) {
  .dialog-content .plan-filters:not(.with-dates) { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .dialog-content .plan-filters > span { grid-column: 1 / -1; }
  .with-dates { grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); }
}
</style>
