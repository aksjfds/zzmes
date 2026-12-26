<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { computed, ref, watch } from 'vue'
import { useCommand } from '@/shared/api/command'
import { service } from '@/shared/api/request'
import { operationName, type ProductVersionKey } from '@/features/engineering'
import { ComplexFormDialog, DialogFieldGrid, DialogQuantity, DialogSection } from '@/shared/dialog'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import type { Bin } from '@/features/inventory'
import { usePage } from '@/features/production-ui'

type Version = ProductVersionKey & { product_name: string; finishing_name: string }
type EntryNode = { node_code: string; operation_node_code: string }
type Entry = {
  item_code: string; item_name: string; entry_point_code: string | null
  processing_nodes: EntryNode[]
}

const props = defineProps<{ bins: Bin[]; initialBin: string }>()
const emit = defineEmits<{ close: []; saved: [warehouse: string] }>()
const submit = useCommand()
const warehouse = ref(props.initialBin)
const keyword = ref('')
const version = ref<Version>()
const item = ref('')
const completed = ref<string[]>([])
const position = ref<string>()
const quantity = ref<number>()
const note = ref('')

const versions = usePage(async () => {
  if (!warehouse.value) return { data: [] }
  const { data } = await service.get<Version[]>('/warehouse-stock/versions', { dialogLookup: true, params: { keyword: keyword.value } })
  return { data: data.map(row => ({ ...row, factory: formatFactoryCode(row) })) }
}, [warehouse, keyword])

function selection() {
  const { product_code, finishing_code, version: number } = version.value!
  return { warehouse_code: warehouse.value, product_code, finishing_code, version: number }
}

const entries = usePage<Entry>(async () => {
  if (!warehouse.value || !version.value) return { data: [] }
  return service.get<Entry[]>('/warehouse-stock/entry-options', { dialogLookup: true, params: selection() })
}, [warehouse, version])
const items = computed(() => [...new Map(entries.rows.value.map(row => [row.item_code, row])).values()])
const positions = computed(() => entries.rows.value.filter(row => row.item_code === item.value))
// 同一物料可能多次入仓。只在匹配的路线中存在唯一最早入库点时自动选定。
const stages = computed(() => positions.value.map(row => ({
  row, codes: new Set(row.processing_nodes.map(node => node.node_code)),
})))
const matching = computed(() => stages.value.filter(stage => completed.value.every(code => stage.codes.has(code))))
const candidates = computed(() => matching.value.filter(stage =>
  !matching.value.some(other => other.codes.size < stage.codes.size &&
    [...other.codes].every(code => stage.codes.has(code))),
).map(stage => stage.row))
const entry = computed(() => candidates.value.length === 1 ? candidates.value[0]
  : candidates.value.find(row => row.entry_point_code === position.value))
const processingOptions = computed(() => {
  const nodes = new Map<string, string>()
  for (const row of positions.value) {
    for (const node of row.processing_nodes) nodes.set(node.node_code, operationName(node.operation_node_code))
  }
  const counts = new Map<string, number>()
  return [...nodes].map(([code, name]) => {
    const occurrence = (counts.get(name) ?? 0) + 1
    counts.set(name, occurrence)
    const repeated = [...nodes.values()].filter(label => label === name).length > 1
    return { code, label: repeated ? name + ' · 第' + occurrence + '次' : name,
      disabled: !matching.value.some(stage => stage.codes.has(code)) }
  })
})
const quantityError = computed(() => quantity.value == null ? '' : quantityIssue('入库数量', quantity.value))
const ready = computed(() => !!warehouse.value && !!version.value && !!entry.value &&
  quantity.value != null && !quantityError.value)

watch(warehouse, () => {
  version.value = undefined
  keyword.value = ''
}, { flush: 'sync' })
watch([warehouse, version], () => { item.value = '' })
watch(items, rows => { if (rows.length === 1) item.value = rows[0]!.item_code })
watch([warehouse, version, item], () => {
  completed.value = []
  quantity.value = undefined
}, { flush: 'sync' })
watch([completed, positions], () => { position.value = undefined }, { deep: true })

function save() {
  if (!ready.value || !entry.value) return false
  return submit('post', '/warehouse-stock/entries', {
    ...selection(), item_code: item.value, entry_point_code: entry.value.entry_point_code,
    completed_operations: completed.value, quantity: quantity.value, note: note.value.trim() || null,
  })
}
</script>

<template>
  <ComplexFormDialog title="登记入库" size="md" :submit="save" :disabled="!ready" submit-text="确认入库"
    success-message="已登记入库" @closed="emit('close')" @success="emit('saved', warehouse)">
    <ElForm label-position="top" @submit.prevent>
      <DialogSection title="入库物料">
        <LoadErrorAlert :message="versions.error.value" :loading="versions.loading.value" @retry="versions.refresh" />
        <LoadErrorAlert :message="entries.error.value" :loading="entries.loading.value" @retry="entries.refresh" />
        <DialogFieldGrid>
          <ElFormItem label="仓位" required>
            <ElSelect v-model="warehouse" placeholder="选择仓位">
              <ElOption v-for="bin in bins" :key="bin.code" :value="bin.code" :label="bin.name" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="厂编" required>
            <ElSelect v-model="version" value-key="factory" :disabled="!warehouse" filterable remote
              :remote-method="(text: string) => keyword = text.trim()" :loading="versions.loading.value"
              placeholder="厂编、品名或表面效果" no-data-text="暂无已发布产品">
              <ElOption v-for="row in versions.rows.value" :key="row.factory" :value="row"
                :label="row.factory + ' · ' + row.product_name + ' · ' + row.finishing_name" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="物料" required>
            <ElSelect v-model="item" filterable :disabled="!version" :loading="entries.loading.value"
              placeholder="选择物料" no-data-text="该仓位没有可登记的物料">
              <ElOption v-for="row in items" :key="row.item_code" :value="row.item_code"
                :label="row.item_code + ' · ' + row.item_name" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="数量" required :error="quantityError">
            <DialogQuantity label="入库数量" v-model="quantity" :max="Number.MAX_SAFE_INTEGER" />
          </ElFormItem>
          <ElFormItem label="已加工工序">
            <ElSelect v-model="completed" multiple clearable :disabled="!processingOptions.length"
              :placeholder="item && !processingOptions.length ? '无加工工序' : '选择工序（选填）'">
              <ElOption v-for="option in processingOptions" :key="option.code" :value="option.code"
                :disabled="option.disabled" :label="option.label" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem v-if="candidates.length > 1" label="入库位置" required>
            <ElSelect v-model="position" placeholder="选择入库位置">
              <ElOption v-for="(row, index) in candidates" :key="row.entry_point_code!" :value="row.entry_point_code!"
                :label="'入库 ' + (index + 1) + (row.processing_nodes.length ? ' · ' + row.processing_nodes.map(n => operationName(n.operation_node_code)).join('、') : '')" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="备注">
            <ElInput v-model="note" type="textarea" :autosize="{ minRows: 1, maxRows: 3 }" placeholder="选填" maxlength="1000" />
          </ElFormItem>
        </DialogFieldGrid>
      </DialogSection>
    </ElForm>
  </ComplexFormDialog>
</template>
