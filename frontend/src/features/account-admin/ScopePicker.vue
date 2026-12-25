<script setup lang="ts">
import { computed } from 'vue'
import type { AccountDepartment, AccountScope } from './api'
import { scopeName } from './scopes'

const props = defineProps<{ department: AccountDepartment }>()
const model = defineModel<AccountScope[]>({ required: true })
const key = (item: AccountScope) => item.scope_type + ':' + item.scope_code
const options = computed(() => {
  const department = props.department
  const groups = new Map<string, AccountScope[]>()
  const add = (group: string, scope_type: AccountScope['scope_type'], scope_code: string) => {
    if (!groups.has(group)) groups.set(group, [])
    groups.get(group)!.push({ scope_type, scope_code })
  }
  add('部门', 'department', department.code)
  if (department.code === 'warehouse') {
    for (const bin of department.warehouses) add('仓位', 'warehouse', bin.code)
  } else {
    for (const node of department.operation_nodes) add(node.group_code ? '车间组' : '工序', 'operation', node.code)
    for (const shop of department.workshops) {
      if (!department.operation_nodes.some(node => node.workshop_code === shop.code)
        || model.value.some(scope => scope.scope_type === 'workshop' && scope.scope_code === shop.code)) {
        add('车间', 'workshop', shop.code)
      }
    }
  }
  return groups
})

function overlaps(left: AccountScope, right: AccountScope) {
  if (left.scope_type === right.scope_type) return false
  const operation = left.scope_type === 'operation' ? left : right
  const workshop = left.scope_type === 'workshop' ? left : right
  if (operation.scope_type !== 'operation' || workshop.scope_type !== 'workshop') return false
  const node = props.department.operation_nodes.find(row => row.code === operation.scope_code)
  const shop = props.department.workshops.find(row => row.code === workshop.scope_code)
  if (!node || !shop) return false
  if (node.workshop_code) return node.workshop_code === shop.code
  return !node.group_code || node.group_code === shop.group_code
}

const value = computed({
  get: () => model.value.map(key),
  set(keys: string[]) {
    const choices = [...options.value.values()].flat()
    const selected = choices.filter(item => keys.includes(key(item)))
    const added = selected.find(item => !model.value.some(current => key(current) === key(item)))
    if (!added) model.value = selected
    else if (added.scope_type === 'department') model.value = [added]
    else model.value = selected.filter(item => item.scope_type !== 'department' && !overlaps(item, added))
  },
})
</script>

<template>
  <ElSelect v-model="value" multiple clearable aria-label="数据范围" placeholder="选择数据范围（可多选）">
    <ElOptionGroup v-for="[name, items] in options" :key="name" :label="name">
      <ElOption v-for="scope in items" :key="key(scope)" :label="scopeName(department, scope)" :value="key(scope)" />
    </ElOptionGroup>
  </ElSelect>
</template>
