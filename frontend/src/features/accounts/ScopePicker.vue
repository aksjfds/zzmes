<script setup lang="ts">
import { computed } from 'vue'
import type { AccountDepartment, AccountScope } from './api'
import { scopeOptions } from './scopes'

const props = defineProps<{ department: AccountDepartment }>()
const model = defineModel<AccountScope[]>({ required: true })
const warehouse = computed(() => props.department.code === 'warehouse')
const value = computed({
  get: () => model.value.map(item => item.scope_code),
  set(codes: string[]) {
    model.value = codes.map(scope_code => ({
      scope_type: warehouse.value ? 'warehouse' : 'operation', scope_code,
    }))
  },
})
</script>

<template>
  <ElSelect v-model="value" multiple clearable aria-label="数据范围" :placeholder="warehouse ? '选择仓位' : '选择工序'">
    <ElOption v-for="item in scopeOptions(department)" :key="item.code" :label="item.name" :value="item.code" />
  </ElSelect>
</template>
