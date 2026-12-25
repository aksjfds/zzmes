<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/app/stores/auth'
import {
  errorText,
  readDialog,
  type ActiveRepair,
  type DispatchMaterial,
  type Execution,
  type InspectionDestination,
  type Submission,
} from '@/features/execution'

const props = defineProps<{ execution: Execution | ActiveRepair; material: DispatchMaterial }>()
const emit = defineEmits<{ open: [submission: Submission] }>()
const targets = ref<InspectionDestination[]>()
const error = ref('')
const retry = ref(0)
const { hasPermission: can } = useAuthStore()
const canRecord = computed(() => props.execution.can_record !== false && (props.execution.kind === 'assignment'
  ? can('grinding:result')
  : (props.execution.repair_mode === 'direct' || props.execution.repair_mode === 'process') && can('repair:result')))
const canSend = computed(() => props.execution.kind === 'assignment'
  ? can(props.execution.inspection_targets?.[0]?.inspection_type === 'main' ? 'grinding:main-inspection' : 'grinding:assignment-issue')
  : props.execution.repair_mode !== 'direct' && can('repair:return'))

watch([() => props.execution, canSend, retry], async ([execution, send], _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  if (!send) {
    targets.value = []
    error.value = ''
    return
  }
  error.value = ''
  if (execution.inspection_targets != null) {
    targets.value = execution.inspection_targets
    return
  }
  targets.value = undefined
  if (!retry.value) {
    error.value = '送检工序加载失败，请重新查询'
    return
  }
  try {
    const { data } = await readDialog<{ data: InspectionDestination[] }>('/workshop/assignments/inspection-options', {
      execution_type: execution.kind, execution_no: execution.no,
    })
    if (active) targets.value = data
  } catch (cause) {
    if (active) error.value = errorText(cause)
  }
}, { immediate: true })
</script>

<template>
  <ElButton v-if="canRecord" link type="primary"
    @click="emit('open', { ...execution, material, targets: [] })">自检录入</ElButton>
  <ElTooltip v-if="error" :content="error">
    <ElButton type="danger" link @click="retry++">重新查询</ElButton>
  </ElTooltip>
  <template v-else-if="targets">
    <ElButton v-if="targets.length" link type="primary" @click="emit('open', { ...execution, material, targets })">
      {{ execution.kind === 'repair' ? '复检' : '送检' }}
    </ElButton>
    <ElText v-else-if="canSend && !canRecord && execution.repair_mode" type="warning">暂无复检目标</ElText>
    <span v-else-if="!canRecord">—</span>
  </template>
  <ElText v-else type="info" size="small">查询中…</ElText>
</template>
