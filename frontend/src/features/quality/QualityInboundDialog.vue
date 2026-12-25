<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { OperationDialog, useDialogRequest } from '@/shared/dialog'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { useCommand } from '@/shared/api/command'
import { readDialogRows, type Bin, type Inbound, type QualityMaterial } from '@/features/inventory'
import { operationName } from '@/features/engineering'
import { departmentNames } from '@/features/organization'
import { useAuthStore } from '@/app/stores/auth'
import { handoffPreview } from '@/features/documents'
import { errorText } from '@/features/execution'

const props = defineProps<{ row: QualityMaterial }>()
defineEmits<{ close: []; saved: [] }>()
const auth = useAuthStore()
const title = props.row.result_type === 'passed' ? '合格入库' : '报废入库'
const [result_no, ...additional_result_nos] = props.row.result_nos
const fromRepair = props.row.result_type === 'scrap' && props.row.repair_balance_id != null
const result = fromRepair
  ? { repair_balance_id: props.row.repair_balance_id, result_type: 'scrap' }
  : { result_no, result_type: props.row.result_type }
const start = useDialogRequest()
const submit = useCommand()
const loading = ref(true)
const error = ref('')
const options = ref<{ label: string; warehouse_code: string; entry_point_code: string | null }[]>([])
const selected = ref<number>()
const destination = computed(() => selected.value == null ? undefined : options.value[selected.value])

async function load() {
  const signal = start()
  loading.value = true
  error.value = ''
  selected.value = undefined
  options.value = []
  try {
    const [routes, bins] = await Promise.all([
      readDialogRows<Inbound>('/material-documents/inbound-options', result, signal),
      readDialogRows<Bin>('/warehouse-stock/bins', {}, signal),
    ])
    if (signal.aborted) return
    const names = new Map(bins.data.map(bin => [bin.code, bin.name]))
    options.value = routes.data.flatMap(route => route.warehouse_codes.map(code => ({
      label: [names.get(code) || code, route.target_item_code, routes.data.length > 1 && route.entry_point_code]
        .filter(Boolean).join(' · '),
      warehouse_code: code, entry_point_code: route.entry_point_code,
    })))
    if (options.value.length === 1) selected.value = 0
    if (!options.value.length) error.value = '无入库去向，请核对路线和仓位。'
  } catch (cause) {
    if (!signal.aborted) error.value = errorText(cause)
  } finally {
    if (!signal.aborted) loading.value = false
  }
}

function preview() {
  if (!destination.value) return false
  const row = props.row
  const source = row.operation_node_code ? operationName(row.operation_node_code)
    : departmentNames[auth.user?.department_code ?? '']
  const warehouse = destination.value.label
  const lines = row.sources?.length ? row.sources.map(origin => ({
    ...row, ...origin, source: operationName(origin.qc_node_code), destination: warehouse,
  })) : [{ ...row, plan_no: row.plan_nos.join('、'), source, destination: warehouse }]
  return handoffPreview(row.result_type === 'passed' ? 'warehouse_in' : 'scrap_in', lines)
}

function save() {
  if (!destination.value) return false
  const { warehouse_code, entry_point_code } = destination.value
  return submit('post', '/material-documents/inbound', {
    ...result, warehouse_code, entry_point_code,
    ...(fromRepair ? { repair_quantity: props.row.quantity } : { additional_result_nos }),
  })
}
onMounted(load)
</script>

<template>
  <OperationDialog section="入库信息"
    :summary="{
      物料: row.item_name + ' · ' + row.item_code, 数量: row.quantity + ' 件',
      计划号: row.plan_nos.join('、'), ...(fromRepair ? { 来源: '返修换件' } : { 结果: row.result_nos.length + ' 笔' }),
    }"
    :title="title" :submit="save" :disabled="!destination"
    :preview="preview" submit-text="确认发出" :success-message="title + '单已发出'"
    @closed="$emit('close')" @success="$emit('saved')">
    <LoadErrorAlert :message="error" :loading="loading" @retry="load" />
    <ElForm label-position="top" @submit.prevent>
      <ElFormItem label="入库去向" required>
        <ElSelect v-model="selected" :loading="loading" placeholder="选择仓位">
          <ElOption v-for="(option, index) in options" :key="index" :label="option.label" :value="index" />
        </ElSelect>
      </ElFormItem>
    </ElForm>
    <ElText type="info">按仓库实收量入库。</ElText>
  </OperationDialog>
</template>
