<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { computed, ref, watch } from 'vue'
import { useCommand } from '@/api/command'
import { service } from '@/api/request'
import { operationName, type ProductEditionKey } from '@/features/process-designer'
import { ComplexFormDialog, DialogFieldGrid, DialogQuantity, DialogSection } from '@/shared/dialog'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import type { Bin } from '../api/materials'
import { usePage } from '../api/usePage'

type Edition = ProductEditionKey & { product_name: string }
type Entry = { item_code: string; item_name: string; entry_point_code: string | null; operations: string[] }

const props = defineProps<{ bins: Bin[]; initialBin: string }>()
const emit = defineEmits<{ close: []; saved: [warehouse: string] }>()
const submit = useCommand()
const warehouse = ref(props.initialBin)
const keyword = ref('')
const edition = ref<Edition>()
const item = ref('')
const entry = ref<Entry>()
const quantity = ref<number>()
const note = ref('')

const editions = usePage(async () => {
  if (!warehouse.value) return { data: [] }
  const { data } = await service.get<Edition[]>('/warehouse-stock/editions', { params: { keyword: keyword.value } })
  return { data: data.map(row => ({ ...row, factory: formatFactoryCode(row) })) }
}, [warehouse, keyword])

function selection() {
  const { product_code, version, edition: number } = edition.value!
  return { warehouse_code: warehouse.value, product_code, version, edition: number }
}

const entries = usePage<Entry>(async () => {
  if (!warehouse.value || !edition.value) return { data: [] }
  return service.get<Entry[]>('/warehouse-stock/entry-options', { params: selection() })
}, [warehouse, edition])
const items = computed(() => [...new Map(entries.rows.value.map(row => [row.item_code, row])).values()])
const positions = computed(() => entries.rows.value.filter(row => row.item_code === item.value))
const quantityError = computed(() => quantity.value == null ? '' : quantityIssue('入库数量', quantity.value))
const ready = computed(() => !!warehouse.value && !!edition.value && !!entry.value &&
  quantity.value != null && !quantityError.value)

watch(warehouse, () => {
  edition.value = undefined
  keyword.value = ''
}, { flush: 'sync' })
watch([warehouse, edition], () => { item.value = '' })
watch(items, rows => { if (rows.length === 1) item.value = rows[0]!.item_code })
watch(positions, rows => { entry.value = rows.length === 1 ? rows[0] : undefined })
watch([warehouse, edition, item], () => { quantity.value = undefined })

function operationLabel(row: Entry) {
  return row.operations.map(code => operationName(code)).join('、')
}

function save() {
  if (!ready.value || !entry.value) return false
  return submit('post', '/warehouse-stock/entries', {
    ...selection(), item_code: item.value, entry_point_code: entry.value.entry_point_code,
    quantity: quantity.value, note: note.value.trim() || null,
  })
}
</script>

<template>
  <ComplexFormDialog title="登记入库" :submit="save" :disabled="!ready" submit-text="确认入库"
    success-message="已登记入库" @closed="emit('close')" @success="emit('saved', warehouse)">
    <ElForm label-position="top" @submit.prevent>
      <DialogSection title="入库物料">
        <LoadErrorAlert :message="editions.error.value" :loading="editions.loading.value" @retry="editions.refresh" />
        <LoadErrorAlert :message="entries.error.value" :loading="entries.loading.value" @retry="entries.refresh" />
        <DialogFieldGrid>
          <ElFormItem label="仓位" required>
            <ElSelect v-model="warehouse" placeholder="选择仓位">
              <ElOption v-for="bin in bins" :key="bin.code" :value="bin.code" :label="bin.name" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="厂编" required>
            <ElSelect v-model="edition" value-key="factory" :disabled="!warehouse" filterable remote
              :remote-method="(text: string) => keyword = text.trim()" :loading="editions.loading.value"
              placeholder="搜索厂编或品名" no-data-text="暂无已发布产品">
              <ElOption v-for="row in editions.rows.value" :key="row.factory" :value="row"
                :label="row.factory + ' · ' + row.product_name" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="物料" required>
            <ElSelect v-model="item" filterable :disabled="!edition" :loading="entries.loading.value"
              placeholder="选择物料" no-data-text="该仓位没有可登记的物料">
              <ElOption v-for="row in items" :key="row.item_code" :value="row.item_code"
                :label="row.item_code + ' · ' + row.item_name" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem v-if="positions.length > 1" :label="positions[0]?.operations.length ? '可领用工序' : '入库位置'" required>
            <ElSelect v-model="entry" value-key="entry_point_code" placeholder="请选择">
              <ElOption v-for="(row, index) in positions" :key="row.entry_point_code ?? row.item_code" :value="row"
                :label="operationLabel(row) || '成品入库 ' + (index + 1)" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem v-else-if="entry?.operations.length" label="可领用工序">{{ operationLabel(entry) }}</ElFormItem>
          <ElFormItem label="数量" required :error="quantityError">
            <DialogQuantity label="入库数量" v-model="quantity" :max="Number.MAX_SAFE_INTEGER" />
          </ElFormItem>
          <ElFormItem class="full-width" label="备注">
            <ElInput v-model="note" type="textarea" :rows="2" maxlength="1000" show-word-limit />
          </ElFormItem>
        </DialogFieldGrid>
      </DialogSection>
    </ElForm>
  </ComplexFormDialog>
</template>
