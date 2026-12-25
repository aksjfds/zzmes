<script setup lang="ts">
import { computed, ref } from 'vue'
import { useCommand } from '@/shared/api/command'
import { DialogFieldGrid, DialogQuantity, OperationDialog } from '@/shared/dialog'
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { type Bin, type WarehouseStock } from '@/features/inventory'

const props = defineProps<{ stock: WarehouseStock; bins: Bin[] }>()
defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const target = ref<string>()
const quantity = ref<number>()
const destination = computed(() => props.bins.find(bin => bin.code === target.value))
const issue = computed(() => quantityIssue('转仓数量', quantity.value, 1, props.stock.quantity))

function save() {
  if (!destination.value || issue.value) return false
  return submit('post', '/warehouse-stock/transfers', {
    stock_in_warehouse_id: props.stock.stock_in_warehouse_id,
    target_warehouse_code: destination.value.code,
    quantity: quantity.value,
  })
}
</script>

<template>
  <OperationDialog title="库存转仓" section="转仓信息" size="md"
    :summary="{ 厂编: formatFactoryCode(stock), 物料: stock.item_code + ' · ' + stock.item_name,
      来源仓位: stock.warehouse_name, 库存: stock.quantity + ' 件' }"
    :disabled="!destination || !!issue" :submit="save" submit-text="确认转仓"
    :success-message="quantity + ' 件已转入' + destination?.name" @success="$emit('saved')" @closed="$emit('close')">
    <ElForm label-position="top" @submit.prevent>
      <DialogFieldGrid>
        <ElFormItem label="目标仓位" required>
          <ElSelect v-model="target" placeholder="选择仓位">
            <ElOption v-for="bin in bins" :key="bin.code" :label="bin.name" :value="bin.code" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="转仓数量" required :error="quantity == null ? '' : issue">
          <template #label>转仓数量 <ElButton link type="primary" @click="quantity = stock.quantity">全部</ElButton></template>
          <DialogQuantity v-model="quantity" label="转仓数量" :max="stock.quantity" :controls="false" />
        </ElFormItem>
      </DialogFieldGrid>
    </ElForm>
  </OperationDialog>
</template>
