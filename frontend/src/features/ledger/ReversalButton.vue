<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useCommand } from '@/shared/api/command'
import { service } from '@/shared/api/request'
import { showActionError } from '@/shared/feedback/actionMessage'
import { OperationDialog, useDialogRequest } from '@/shared/dialog'
import { actionLabel, type LedgerRow } from '@/features/inventory'

type Preview = {
  blocked_reason: string | null
  quantity: number | null
  item_name: string | null
  worker_name: string | null
  process_name: string | null
}
const effects: Record<string, string> = {
  warehouse_transfer: '将本次转入的库存退回原仓位。',
  manual_stock: '扣回本次登记入库的库存。',
  material_move_requisition_create: '撤回发料单，物料退回来源。',
  material_move_internal_create: '撤回移料单，物料退回来源。',
  material_move_inbound_create: '撤回入库单，物料退回来源。',
  qc_direct_transfer_create: '撤回回料单，物料退回来源。',
  purchase_receipt: '扣回本次实收库存，恢复采购待收数量和工序进度。',
  stamp_input: '扣回本次投料，恢复计划可用数量。',
  stamp_output: '撤回送检单及本次出料，恢复计划可用数量。',
  stamp_reinspect: '撤回复检送检单，恢复返修料。',
  assignment_create: '解除本次派工，恢复原物料和加工进度。',
  repair_create: '恢复待返修状态。如有换件，同时退回新件并撤销旧件报废。',
  execution_complete: '撤回加工结算，恢复原派工物料。',
  direct_result_record: '恢复加工中状态，可重新录入或送检。',
  freeze_transfer: '撤回转仓送检单，物料退回原工序并保留加工进度。',
  inspection_send: '撤回送检单，恢复送检前的物料。',
  inspection_receive: '恢复送检单待接收状态和在单物料。',
  quality_assignment_create: '解除质检工人绑定，恢复待派检状态。',
  inspection_result_record: '恢复待检验状态。',
  material_request_create: '取消本次领料申请。',
  material_move_receive: '恢复待接收状态和在单物料。',
  qc_direct_transfer_receive: '恢复回料单待接收状态和在单物料。',
  sales_shipment_create: '取消本张销售出库单。',
  sales_shipment_confirm: '恢复库存，扣回本次交货量，出库单恢复待出库。',
}
const props = defineProps<{ operation: LedgerRow }>()
const emit = defineEmits<{ reversed: [] }>()
const submit = useCommand()
const start = useDialogRequest()
const path = '/operations/reversal'
const preview = ref<Preview>()
const visible = ref(false)
const reason = ref('')
const opening = ref(false)

watch(() => props.operation, () => {
  preview.value = undefined
})

async function check() {
  preview.value = undefined
  const row = props.operation
  const signal = start()
  try {
    const { data } = await service.get<Preview>(path, { params: { ledger_no: row.no }, signal })
    if (!signal.aborted && row === props.operation) preview.value = data
  } catch (cause) {
    if (!signal.aborted && row === props.operation) showActionError(cause, '无法核对撤回条件，请重试')
  }
}

async function open() {
  if (opening.value) return
  opening.value = true
  await check()
  opening.value = false
  if (preview.value?.blocked_reason) {
    ElMessage.warning(preview.value.blocked_reason)
    return
  }
  if (!preview.value) return
  reason.value = ''
  visible.value = true
}

function reverse() {
  return submit('post', path, { reason: reason.value.trim() }, { ledger_no: props.operation.no })
}
</script>

<template>
  <ElButton link type="danger" :loading="opening" @click="open">撤回</ElButton>
  <OperationDialog section="撤回信息"
    :summary="{
      业务单号: operation.record_no, 流水号: operation.no,
      ...(preview?.item_name && { 物料: preview.item_name }),
      ...(preview?.quantity && { 数量: preview.quantity + ' 件' }),
      ...(preview?.worker_name && { 加工工人: preview.worker_name }),
      ...(preview?.process_name && { 加工工艺: preview.process_name }),
    }"
    v-if="visible" :title="'撤回' + actionLabel(operation)"
    :submit="reverse" :disabled="!reason.trim()" submit-text="确认撤回" success-message="操作已撤回"
    @success="emit('reversed')" @closed="visible = false">
    <ElAlert type="warning" :closable="false" :title="effects[operation.action_kind] || '确认后将撤回本次操作。'" />
    <ElForm label-position="top" @submit.prevent>
      <ElFormItem label="撤回原因" required>
        <ElInput v-model="reason" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="填写撤回原因" />
      </ElFormItem>
    </ElForm>
  </OperationDialog>
</template>
