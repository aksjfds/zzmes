<script setup lang="ts">
import { computed } from 'vue'
import { DetailDialog, DialogTable } from '@/shared/dialog'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import type { AccountDirectory, ManagedAccount } from './api'
import { scopeSummary } from './scopes'

const props = defineProps<{ directory: AccountDirectory; account: ManagedAccount }>()
const rows = computed(() => {
  const department = props.directory.departments.find(item => item.code === props.account.account_department)
  const labels = new Map(department?.permissions.map(item => [item.code, item.group + ' · ' + item.label]))
  const operators = new Map(props.directory.accounts.map(item => [item.id, item.name]))
  const difference = (left: string[], right: string[]) =>
    left.filter(code => !right.includes(code)).map(code => labels.get(code) ?? code).join('、')
  return props.directory.permission_logs.filter(log => log.user_id === props.account.id).map(log => {
    const before = log.before_state?.permissions ?? []
    const after = log.after_state.permissions
    const oldScope = scopeSummary(department, log.before_state?.scopes ?? [])
    const newScope = scopeSummary(department, log.after_state.scopes)
    const added = difference(after, before)
    const removed = difference(before, after)
    const changes = [
      !log.before_state ? '初始授权' : '',
      added && '开启 ' + added,
      removed && '关闭 ' + removed,
      oldScope !== newScope && '范围 ' + (log.before_state ? oldScope + ' → ' : '') + newScope,
    ].filter(Boolean)
    return {
      id: log.id, time: formatBusinessDateTime(log.created_at), operator: operators.get(log.operator_id) ?? '—',
      changes: changes.length ? changes : ['权限和范围未变'],
    }
  })
})
</script>

<template>
  <DetailDialog :title="'授权记录 · ' + account.name" size="xl">
    <DialogTable :rows="rows" row-key="id" empty-text="最近 100 次授权中暂无该账户的记录">
      <ElTableColumn prop="time" label="时间" width="155" />
      <ElTableColumn prop="operator" label="操作人" width="110" />
      <ElTableColumn label="变更内容" min-width="250">
        <template #default="{ row }">
          <div v-for="change in row.changes" :key="change">{{ change }}</div>
        </template>
      </ElTableColumn>
    </DialogTable>
  </DetailDialog>
</template>
