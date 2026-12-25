<script setup lang="ts">
import { computed, ref } from 'vue'
import PracticeGuide from '@/shared/practice/PracticeGuide.vue'
import { useAuthStore } from '@/stores/auth'
import { operationName } from '@/features/process-designer'
import MaterialRequestsPanel from '../components/MaterialRequestsPanel.vue'
import { requestScenario, type RequestProgress } from './request'

defineEmits<{ exit: []; restart: [] }>()
const user = useAuthStore().user!
const department = user.department_code!
const defaults: Record<string, string> = {
  stamp: 'OP-ST', machining: 'OP-CNC', polishing: 'OP-GRINDING', assembly: 'OP-ASSEMBLY', outsource: 'OP-OUTSOURCE',
}
const operation = user.operation_node_codes?.[0] ?? defaults[department]!
const { api, task, bin, item, amount, reclaim } = requestScenario(department, operation)
const tab = ref('start')
const progress = ref<RequestProgress>({ open: false, warehouse: '', selected: false })
const done = ref(false)
const steps = [
  { target: 'requests', text: '进入「领料申请」，为计划 ' + task.plan_no + ' 申请 ' + amount + ' 件' + item.item_name + '。' },
  { target: 'create', text: '点击「申请领料」，填写新的领料申请。' },
  { target: 'task', text: '选择计划 ' + task.plan_no + ' 的' + operationName(operation) + '任务，核对物料「' + task.item_name + '」。' },
  ...(reclaim ? [] : [{ target: 'bin', text: '选择「' + bin.name + '」查看可领物料。' }]),
  { target: 'item', text: (reclaim ? '冻结转仓料从半成品仓领回。' : '') + '勾选「' + item.item_name + '」。库存 120 件，本次最多可申请 80 件。' },
  { target: 'quantity', text: '在「申请数」中填入 ' + amount + '。' },
  { target: 'submit', text: '核对仓位、物料和数量，点击「提交申请」。本次仅模拟提交。' },
]
const target = computed(() => {
  const p = progress.value
  if (tab.value !== 'requests') return 'requests'
  if (!p.open) return 'create'
  if (p.task !== task.id) return 'task'
  if (!reclaim && p.warehouse !== bin.code) return 'bin'
  if (!p.selected) return 'item'
  return p.quantity === amount ? 'submit' : 'quantity'
})
const hint = computed(() => {
  const p = progress.value
  if (target.value === 'task' && p.task) return '计划号不符，请重新选择 ' + task.plan_no + '。'
  if (target.value === 'bin' && p.warehouse) return '该仓位没有目标物料，请改选' + bin.name + '。'
  if (target.value === 'quantity' && p.quantity !== 1) return '本次练习需要 ' + amount + ' 件，请修改申请数。'
  return ''
})
</script>

<template>
  <PracticeGuide title="申请领料" :steps="steps" :index="steps.findIndex(s => s.target === target)"
    :hint="hint" :result="done ? '已模拟申请' + item.item_name + ' ' + amount + ' 件，待仓库处理。申请不占库存，退出后清除练习数据。' : ''"
    @exit="$emit('exit')" @restart="$emit('restart')">
    <ElTabs v-model="tab">
      <ElTabPane label="工作台" name="start" :disabled="done">
        <ElCard shadow="never">
          <template #header><strong>练习任务</strong></template>
          <p>为 {{ task.plan_no }} 的{{ operationName(operation) }}工序，从{{ bin.name }}申请 {{ amount }} 件{{ item.item_name }}。</p>
          <ElText type="info">练习使用模拟数据，不会提交到仓库。</ElText>
        </ElCard>
      </ElTabPane>
      <ElTabPane name="requests" lazy>
        <template #label><span data-practice="requests">领料申请</span></template>
        <MaterialRequestsPanel v-if="tab === 'requests'" :processing="false" :practice="api"
          :practice-ready="target === 'submit'" :practice-done="done"
          @progress="progress = $event" @completed="done = true" />
      </ElTabPane>
    </ElTabs>
  </PracticeGuide>
</template>
