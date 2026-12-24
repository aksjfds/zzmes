<script setup lang="ts">
import { ElButton } from 'element-plus'
import { useRefreshCooldown } from './useRefreshCooldown'

const props = defineProps<{
  loading?: boolean
  disabled?: boolean
  cooldown?: ReturnType<typeof useRefreshCooldown>
}>()
const emit = defineEmits<{ refresh: [] }>()
const { cooling, start } = props.cooldown ?? useRefreshCooldown()

function refresh() {
  if (!props.loading && !props.disabled && start()) emit('refresh')
}
</script>

<template>
  <ElButton :loading="loading" :disabled="disabled || cooling" @click="refresh"><slot>刷新</slot></ElButton>
</template>
