<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { DialogQuantity, useConfirm } from '@/shared/dialog'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { materialIdentity, materialIdentityColumns } from '@/shared/format/materialIdentity'
import { useCompactViewport } from '@/shared/layout/useCompactViewport'

import { computed, watch } from 'vue'
import { nextPartNumber } from '../domain/bomNumbers'
import type { BomItem } from '../domain/types'

const confirmAction = useConfirm()
const compact = useCompactViewport()
const props = defineProps<{
  modelValue: BomItem[]
  factoryCode: string
  productName: string
  finishingName: string
  readonly?: boolean
  structureLocked?: boolean
  canSave?: boolean
  dirty?: boolean
  saving?: boolean
}>()
const emit = defineEmits<{
  'update:modelValue': [value: BomItem[]]
  save: []
}>()
const factoryPrefix = computed(() => props.factoryCode.trim() ? `${props.factoryCode.trim()}-` : '')

function update(index: number, field: keyof BomItem, value: string | number | undefined) {
  if (props.readonly || props.saving) return
  const rows = props.modelValue.map((item) => ({ ...item }))
  const row = rows[index]
  if (!row) return
  Object.assign(row, { [field]: value })
  emit('update:modelValue', rows)
}

function addRow() {
  if (props.readonly || props.saving) return
  const partNo = nextPartNumber(props.factoryCode, props.modelValue)
  emit('update:modelValue', [
    ...props.modelValue,
    { part_name: '', part_code: partNo, usage_quantity: 1, remark: '' },
  ])
}

async function removeRow(index: number) {
  const row = props.modelValue[index]
  if (!row || !await confirmAction({
    type: 'danger', title: '删除配件', message: `确定删除配件 ${row.part_name || row.part_code || '第 ' + (index + 1) + ' 行'}？`,
    confirmText: '删除',
  })) return
  if (props.modelValue[index] !== row) return
  if (props.readonly || props.saving) return
  emit('update:modelValue', props.modelValue.filter((_, itemIndex) => itemIndex !== index))
}

watch(factoryPrefix, (prefix, previous) => {
  if (props.readonly || props.structureLocked || !prefix) return
  const rows = props.modelValue.map(item => ({ ...item }))
  for (const row of rows) {
    if (previous && row.part_code.startsWith(previous)) {
      row.part_code = prefix + row.part_code.slice(previous.length)
    }
  }
  for (const row of rows.filter(row => !row.part_code.trim())) {
    row.part_code = nextPartNumber(props.factoryCode, rows)
  }
  if (rows.some((row, index) => row.part_code !== props.modelValue[index]?.part_code)) emit('update:modelValue', rows)
}, { immediate: true })

function fieldError(index: number, field: 'part_name' | 'part_code' | 'usage_quantity') {
  const item = props.modelValue[index]
  if (!item) return '必填'
  if (field === 'usage_quantity') return quantityIssue('用量', item.usage_quantity)
  if (!item[field].trim()) return field === 'part_code' ? '请填写厂编' : '请填写名称'
  if (
    field === 'part_code'
    && props.modelValue.some((row, rowIndex) =>
      rowIndex !== index && row.part_code.trim() === item.part_code.trim(),
    )
  ) return '配件厂编重复'
  return ''
}
function bomIdentity(row: BomItem) { return { ...row, part_no: row.part_code, factory_code: props.factoryCode, product_name: props.productName, finishing_name: props.finishingName } }
</script>

<template>
  <section class="bom-editor">
    <div class="section-heading" :class="{ 'is-editing': !readonly }">
      <div>
        <h2>配件BOM</h2>

      </div>
      <slot v-if="readonly" name="view-actions" />
      <div v-if="!readonly" class="heading-actions">
        <ElButton v-if="!structureLocked" plain :disabled="saving" @click="addRow">新增配件</ElButton>
        <ElButton
          v-if="canSave"
          type="primary"
          :disabled="!dirty"
          :loading="saving"
          @click="emit('save')"
        >保存</ElButton>
        <slot name="edit-actions" />
      </div>
    </div>
    <ResizableTable width-key="engineering.bom-editor" :data="modelValue" :empty-text="readonly ? '暂无配件' : '请至少添加一个配件'">
      <ElTableColumn v-if="readonly" v-for="field in materialIdentityColumns" :key="field.key" :label="field.label" :width="field.width" :min-width="field.minWidth" :class-name="field.className">
        <template #default="{ row: materialRow }">
          {{ materialIdentity(bomIdentity(materialRow))[field.key] }}
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="!readonly" label="厂编" min-width="170">
        <template #default="{ row, $index }">
          <ElFormItem class="prefixed-field" :error="fieldError($index, 'part_code')">
            <ElInput
              :model-value="row.part_code"
              :disabled="saving || structureLocked"
              maxlength="200"
              placeholder="配件厂编"
              :aria-label="`第 ${$index + 1} 行配件厂编`"
              @update:model-value="update($index, 'part_code', $event)"
            />
          </ElFormItem>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="!readonly" label="配件" min-width="260">
        <template #default="{ row, $index }">
          <ElFormItem class="prefixed-field" :error="fieldError($index, 'part_name')">
            <ElInput
              :model-value="row.part_name"
              :disabled="saving"
              placeholder="如主体"
              :aria-label="`第 ${$index + 1} 行配件名称`"
              @update:model-value="update($index, 'part_name', $event)"
            >
              <template v-if="productName" #prefix>
                <span class="input-prefix" :title="productName">{{ productName }}-</span>
              </template>
            </ElInput>
          </ElFormItem>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="!readonly" label="表面效果" min-width="120"><template #default>{{ finishingName || '—' }}</template></ElTableColumn>
      <ElTableColumn label="用量" width="140">
        <template #default="{ row, $index }">
          <span v-if="readonly" class="readonly-value numeric">{{ row.usage_quantity }}</span>
          <ElFormItem v-else :error="fieldError($index, 'usage_quantity')">
            <DialogQuantity label="配件用量"
              :model-value="row.usage_quantity"
              :disabled="saving || structureLocked"
              :min="1"
              :step="1"
              :aria-label="`第 ${$index + 1} 行用量`"
              @update:model-value="update($index, 'usage_quantity', $event)"
            />
          </ElFormItem>
        </template>
      </ElTableColumn>
      <ElTableColumn label="备注" min-width="180">
        <template #default="{ row, $index }">
          <span v-if="readonly" class="readonly-value">{{ row.remark || '—' }}</span>
          <ElInput
            v-else
            :model-value="row.remark ?? ''"
            :disabled="saving"
            placeholder="可为空"
            :aria-label="`第 ${$index + 1} 行备注`"
            @update:model-value="update($index, 'remark', $event)"
          />
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="!readonly && !structureLocked" label="操作" width="84" :fixed="compact ? false : 'right'" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ $index }">
          <ElButton type="danger" link :disabled="saving" @click="removeRow($index)">删除</ElButton>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </section>
</template>

<style scoped>
.prefixed-field :deep(.el-input__prefix) { max-width: 45%; }
.prefixed-field :deep(.el-input__prefix-inner) { min-width: 0; }
.prefixed-field :deep(.el-input:has(.input-prefix)) { height: auto; }
.input-prefix { white-space: normal; overflow-wrap: anywhere; line-height: 1.4; }

.section-heading { display: flex; align-items: center; justify-content: space-between; gap: 24px; margin-bottom: 16px; }
.heading-actions { display: flex; align-items: center; flex: none; gap: 8px; }
.heading-actions :deep(.el-button + .el-button) { margin-left: 0; }
h2 { margin: 0 0 5px; font-size: 20px; }
p { margin: 0; color: var(--el-text-color-secondary); font-size: 14px; }
.bom-editor :deep(.el-form-item:has(.el-form-item__error)) { padding-block: 20px; }
.bom-editor :deep(.el-input-number) { width: 100%; }
.readonly-value { color: var(--erp-text); overflow-wrap: anywhere; }
.numeric { font-variant-numeric: tabular-nums; }
@media (max-width: 600px) {
  .section-heading.is-editing { align-items: flex-start; flex-direction: column; gap: 10px; }
  .heading-actions { display: grid; width: 100%; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .heading-actions :deep(.el-button) { width: 100%; margin: 0; }
}
</style>
