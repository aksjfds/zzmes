<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  ComplexFormDialog, DialogFieldGrid, DialogQuantity, DialogSection,
  DialogSummary, DialogTable, useDialogRequest,
} from '@/shared/dialog'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import { errorMessage, showActionError, warnInput } from '@/shared/feedback/actionMessage'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { queryPlan, usePlanCommands } from './plans'
import type { PlanItem, PlanItemInput, ProductionPlan } from './types'

const props = defineProps<{ source?: ProductionPlan; draft?: ProductionPlan }>()
const emit = defineEmits<{ saved: []; close: [] }>()
const commands = usePlanCommands()
const start = useDialogRequest()
const visible = ref(true)
const source = ref(props.source)
const no = ref(props.draft?.no ?? '')
const note = ref(props.draft?.note ?? '')
const loading = ref(false)
const loadError = ref('')
const saving = ref(false)
const error = ref('')
const selected = ref<Record<number, boolean>>({})
const quantities = ref<Record<number, number>>({})
for (const item of props.draft?.items ?? []) {
  if ('source_plan_item_id' in item && item.source_plan_item_id) {
    selected.value[item.source_plan_item_id] = true
    quantities.value[item.source_plan_item_id] = item.quantity
  }
}
const lines = computed(() => (source.value?.items ?? []).filter(
  (row): row is PlanItem & { order_item_id: number } => 'order_item_id' in row,
))
const chosen = computed(() => lines.value.filter(row => selected.value[row.id]))

async function loadSource() {
  const number = props.draft?.source_plan_no
  if (source.value || !number || loading.value) return
  const signal = start()
  loading.value = true
  loadError.value = ''
  try {
    const data = await queryPlan('production', number, signal)
    if (!signal.aborted) source.value = data
  } catch (cause) {
    if (!signal.aborted) loadError.value = errorMessage(cause, '来源计划加载失败')
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
onMounted(loadSource)

async function save() {
  if (saving.value || !source.value || !visible.value) return
  if (!chosen.value.length) {
    error.value = warnInput('请勾选需要补料的明细')
    return
  }
  const items: PlanItemInput[] = []
  for (const [index, line] of lines.value.entries()) {
    if (!selected.value[line.id]) continue
    const quantity = quantities.value[line.id]
    const issue = quantityIssue('补料数量', quantity)
    if (issue || quantity == null) {
      error.value = warnInput(`第 ${index + 1} 行 ${formatFactoryCode(line)}，${issue}`)
      return
    }
    const { product_code, finishing_code, version, order_item_id } = line
    items.push({ source_plan_item_id: line.id, order_item_id, product_code, finishing_code, version, quantity })
  }
  saving.value = true
  error.value = ''
  try {
    await commands.save('production', {
      no: no.value.trim(), note: note.value.trim(), items,
      order_no: source.value.order_no, source_plan_no: source.value.no,
    }, props.draft)
    ElMessage.success('补料计划草稿已保存')
    emit('saved')
  } catch (cause) {
    error.value = showActionError(cause, '保存补料计划失败')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <ComplexFormDialog v-model="visible" :title="draft ? '编辑补料计划' : '创建补料计划'"
    size="complex" :busy="saving" @closed="emit('close')">
    <LoadErrorAlert :message="loadError" :loading="loading" @retry="loadSource" />
    <ElForm label-position="top" :disabled="saving || !source" @submit.prevent="save" @input="error = ''">
      <DialogSection title="计划资料">
        <DialogSummary :items="{ 来源计划: source?.no ?? draft?.source_plan_no, 客户单号: source?.order_no ?? draft?.order_no }" />
        <DialogFieldGrid>
          <ElFormItem label="计划号">
            <ElInput v-model="no" :disabled="!!draft" maxlength="200" placeholder="留空自动生成" />
          </ElFormItem>
          <ElFormItem label="备注"><ElInput v-model="note" maxlength="1000" placeholder="选填" clearable /></ElFormItem>
        </DialogFieldGrid>
      </DialogSection>
      <DialogSection title="补料明细">
        <DialogTable v-loading="loading" :rows="lines" row-key="id">
          <ElTableColumn width="54" align="center" label="选择">
            <template #default="{ row, $index }">
              <ElCheckbox v-model="selected[row.id]" :aria-label="`选择第 ${$index + 1} 行 ${formatFactoryCode(row)}`" @change="error = ''" />
            </template>
          </ElTableColumn>
          <ElTableColumn type="index" label="序号" width="60" align="center" />
          <ElTableColumn label="厂编" min-width="140">
            <template #default="{ row }">
              {{ formatFactoryCode(row) }}<br>{{ row.product_name }}
            </template>
          </ElTableColumn>
          <ElTableColumn label="已入库 / 原计划数" min-width="165" align="right">
            <template #default="{ row }">
              <QuantityPair :actual="row.completed_quantity" :total="row.quantity" />
            </template>
          </ElTableColumn>
          <ElTableColumn label="补料数量" min-width="160">
            <template #default="{ row }">
              <DialogQuantity v-model="quantities[row.id]" :disabled="!selected[row.id]" label="补料数量" />
            </template>
          </ElTableColumn>
        </DialogTable>
      </DialogSection>
    </ElForm>
    <template #leading>
      <ElAlert v-if="error" type="error" :title="error" :closable="false" />
      <span v-else>已选 {{ chosen.length }} 条明细</span>
    </template>
    <template #footer>
      <ElButton type="primary" :disabled="!source" :loading="saving" @click="save">{{ draft ? '保存修改' : '保存草稿' }}</ElButton>
    </template>
  </ComplexFormDialog>
</template>
