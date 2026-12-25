<script setup lang="ts">
import { computed, ref } from 'vue'
import { ComplexFormDialog } from '@/shared/dialog'
const value = defineModel<string | number>()
const show = ref(false)
const selected = ref<string[]>([])
const stock = [
  { code: 'Z8739', edition: 'B01', count: 50 },
  { code: 'Z8750', edition: 'A01', count: 70 },
  { code: 'Z8739', edition: 'B02', count: 30 },
]
const rows = computed(() => stock.filter(row => !selected.value.length || selected.value[0]?.startsWith(row.code + '-')))
function toggle(code: string) {
  if (selected.value.includes(code)) selected.value = selected.value.filter(key => key !== code)
  else selected.value.push(code)
}
function open() {
  selected.value = value.value ? String(value.value).split('、') : []
  show.value = true
}
function confirm() {
  value.value = [...selected.value].sort().join('、')
  show.value = false
}
</script>
<template>
  <ElButton link type="primary" :data-practice="show ? undefined : 'field0'" @click="open">{{ value || '选择库存' }}</ElButton>
  <ComplexFormDialog v-model="show" title="成品库存" size="md">
    <div data-practice="field0">
      <ElTable :data="rows">
        <ElTableColumn label="仓位" min-width="100"><template #default>成品仓1</template></ElTableColumn>
        <ElTableColumn label="厂编" min-width="130"><template #default="{ row }">{{ row.code }}-{{ row.edition }}</template></ElTableColumn>
        <ElTableColumn label="库存" prop="count" width="80" />
        <ElTableColumn label="操作" fixed="right" width="90">
          <template #default="{ row }">
            <ElButton link type="primary" @click="toggle(row.code + '-' + row.edition)">
              {{ selected.includes(row.code + '-' + row.edition) ? '取消选择' : '选择' }}
            </ElButton>
          </template>
        </ElTableColumn>
      </ElTable>
    </div>
    <template #footer><ElButton type="primary" :disabled="!selected.length" @click="confirm">确认选择</ElButton></template>
  </ComplexFormDialog>
</template>
