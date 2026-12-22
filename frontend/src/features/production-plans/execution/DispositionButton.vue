<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { errorText, read, type Execution, type InspectionDestination, type Submission } from './workshop'

const props = defineProps<{ execution: Execution }>()
const emit = defineEmits<{ open: [submission: Submission] }>()
const targets = ref<InspectionDestination[]>()
const error = ref('')
const retry = ref(0)
const { hasPermission: can } = useAuthStore()
const canRecord = computed(() => props.execution.kind === 'assignment'
  ? can('grinding:result')
  : props.execution.repair_mode === 'direct' && can('repair:result'))
const canSend = computed(() => props.execution.kind === 'assignment'
  ? can('grinding:assignment-issue')
  : props.execution.repair_mode !== 'direct' && can('repair:return'))

watch([() => props.execution, canSend, retry], async ([execution, send], _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  if (!send) {
    targets.value = []
    error.value = ''
    return
  }
  targets.value = undefined
  error.value = ''
  try {
    const { data } = await read<{ data: InspectionDestination[] }>('/workshop/assignments/inspection-options', {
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
    @click="emit('open', { ...execution, targets: [] })">录入</ElButton>
  <ElTooltip v-if="error" :content="error">
    <ElButton type="danger" link @click="retry++">重新查询</ElButton>
  </ElTooltip>
  <template v-else-if="targets">
    <ElButton v-if="targets.length" link type="primary" @click="emit('open', { ...execution, targets })">
      {{ execution.repair_mode === 'main' ? '复检' : execution.repair_mode === 'process' ? '过程复检' : '送检' }}
    </ElButton>
    <ElText v-else-if="canSend && execution.repair_mode" type="warning">暂无复检目标</ElText>
    <span v-else-if="!canRecord">—</span>
  </template>
  <ElText v-else type="info" size="small">查询中…</ElText>
</template>
