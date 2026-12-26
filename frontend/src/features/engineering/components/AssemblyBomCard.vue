<script setup lang="ts">
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import type { AssemblyBomItem } from '../domain/types'

const props = defineProps<{ items: AssemblyBomItem[]; finishingName: string; editable?: boolean; saving?: boolean; structureLocked?: boolean; editableRows?: boolean[] }>()
const emit = defineEmits<{ 'update:items': [items: AssemblyBomItem[]] }>()

function canEdit(index: number) {
  return props.editable && props.editableRows?.[index]
}

function updateLabel(index: number, field: 'assembly_code' | 'assembly_name' | 'remark', value: string) {
  if (!props.editable || props.saving) return
  emit('update:items', props.items.map((item, i) => i === index ? { ...item, [field]: value } : item))
}

function componentLabel(item: AssemblyBomItem) {
  return item.components.map(part => `${part.item_code} × ${part.usage_quantity}`).join('、')
}
</script>

<template>
  <DataTableCard>
    <template #title>装配体BOM</template>
    <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    <ResizableTable width-key="engineering.assembly-bom" :data="items" empty-text="正式流程暂无装配体">
      <ElTableColumn prop="assembly_code" label="厂编" width="170" class-name="data-reference">
        <template #default="{ row, $index }">
          <ElInput v-if="canEdit($index) && !structureLocked" :model-value="row.assembly_code" :disabled="saving" maxlength="256"
            :aria-label="'第 ' + ($index + 1) + ' 行装配体厂编'" @update:model-value="updateLabel($index, 'assembly_code', $event)" />
          <span v-else>{{ row.assembly_code }}</span>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="assembly_name" label="装配体名称" min-width="220" class-name="data-primary">
        <template #default="{ row, $index }">
          <ElInput v-if="canEdit($index)" :model-value="row.assembly_name" :disabled="saving" maxlength="500"
            :aria-label="'第 ' + ($index + 1) + ' 行装配体名称'" @update:model-value="updateLabel($index, 'assembly_name', $event)" />
          <span v-else>{{ row.assembly_name }}</span>
        </template>
      </ElTableColumn>
      <ElTableColumn label="表面效果" min-width="120"><template #default>{{ finishingName }}</template></ElTableColumn>
      <ElTableColumn label="组成配件及用量" min-width="300"><template #default="{ row }">{{ componentLabel(row) }}</template></ElTableColumn>
      <ElTableColumn prop="remark" label="备注" min-width="180">
        <template #default="{ row, $index }">
          <ElInput v-if="canEdit($index)" :model-value="row.remark ?? ''" :disabled="saving" maxlength="1000"
            placeholder="可为空" :aria-label="'第 ' + ($index + 1) + ' 行装配体备注'" @update:model-value="updateLabel($index, 'remark', $event)" />
          <span v-else>{{ row.remark || '—' }}</span>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </DataTableCard>
</template>
