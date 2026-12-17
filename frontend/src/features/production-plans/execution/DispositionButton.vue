<script setup lang="ts">
import { ref, watch } from 'vue'
import { errorText, read, type Execution, type InspectionDestination, type Submission } from './workshop'

const props = defineProps<{ execution: Execution }>()
const emit = defineEmits<{ open: [submission: Submission] }>()
const targets = ref<InspectionDestination[]>()
const error = ref('')
const retry = ref(0)

watch([() => props.execution, retry], async ([execution], _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  if (execution.repair_mode === 'direct') {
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
  <ElButton v-if="!execution.repair_mode || execution.repair_mode === 'direct'" link type="primary"
    @click="emit('open', { ...execution, targets: [] })">录入</ElButton>
  <ElTooltip v-if="error" :content="error">
    <ElButton type="danger" link @click="retry++">重新查询</ElButton>
  </ElTooltip>
  <template v-else-if="targets">
    <ElButton v-if="targets.length" link type="primary" @click="emit('open', { ...execution, targets })">
      {{ execution.repair_mode === 'main' ? '复检' : execution.repair_mode === 'process' ? '过程复检' : '送检' }}
    </ElButton>
    <ElText v-else-if="execution.repair_mode && execution.repair_mode !== 'direct'" type="warning">暂无复检目标</ElText>
  </template>
  <ElText v-else type="info" size="small">查询中…</ElText>
</template>
