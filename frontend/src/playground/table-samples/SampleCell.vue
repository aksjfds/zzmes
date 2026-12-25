<script setup lang="ts">
import { computed } from 'vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import CompletedProcessTags from '@/shared/table/CompletedProcessTags.vue'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import ReferenceLinks from '@/shared/table/ReferenceLinks.vue'
import type { Cell } from './sample'

const props = defineProps<{ value: Cell; label: string; buttons: boolean }>()
const pair = computed(() => typeof props.value === 'string' && /^\d+ \/ \d+$/.test(props.value)
  ? props.value.split(' / ').map(Number) : null)

function tagType(value: string) {
  if (value === '报废') return 'danger'
  if (value === '已冻结') return 'primary'
  if (['停用', '已取消', '已结单', '空闲'].includes(value)) return 'info'
  if (value.startsWith('待') || ['草稿', '已冻结'].includes(value)) return 'warning'
  if (['合格', '启用', '已接收', '已完成', '已检验', '已出库'].includes(value)) return 'success'
  return 'primary'
}
</script>

<template>
  <template v-if="buttons && value">
    <ElButton v-for="action in String(value).split(' ').filter(Boolean)" :key="action"
      link :type="['移除', '取消', '取消计划', '删除'].includes(action) ? 'danger' : 'primary'"
      aria-disabled="true" tabindex="-1" class="sample-action">{{ action }}</ElButton>
  </template>
  <input v-else-if="label === '单选'" type="radio" disabled :checked="value === '是'" aria-label="选择工艺" />
  <ElCheckbox v-else-if="label === '选择'" disabled :model-value="value === '是'" />
  <template v-else-if="label === '操作内容'">
    <ElTag size="small">{{ Array.isArray(value) ? value[0] : value }}</ElTag>
    <div v-if="Array.isArray(value)" class="erp-muted">{{ value[1] }}</div>
  </template>
  <ElTag v-else-if="value && ['状态', '质量'].includes(label)" size="small" :type="tagType(String(value))">{{ value }}</ElTag>
  <ReferenceLinks v-else-if="label === '生产计划' && value !== '—'" :numbers="Array.isArray(value) ? value : [String(value)]" readonly />
  <QuantityPair v-else-if="pair" :actual="pair[0]!" :total="pair[1]!" />
  <template v-else-if="label === '订单数' && typeof value === 'number'">{{ value.toLocaleString('zh-CN') }}</template>
  <template v-else-if="label === '厂编' && Array.isArray(value) && value[1] === '已冻结'">
    {{ value[0] }} <ElTag type="primary" size="small">{{ value[1] }}</ElTag>
  </template>
  <template v-else-if="label === '上游 / 下游' && Array.isArray(value)">{{ value.join(' / ') }}</template>
  <CompletedProcessTags v-else-if="['已加工', '已加工工序', '已加工工艺'].includes(label) && Array.isArray(value)" :names="value" />
  <TableIdentity v-else-if="Array.isArray(value)" :primary="value[0]" :secondary="value[1]" />
  <template v-else>{{ value }}</template>
</template>

<style scoped>
.sample-action { cursor: default; }
</style>
