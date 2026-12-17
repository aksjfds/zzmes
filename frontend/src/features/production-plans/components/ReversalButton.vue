<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useCommand } from '@/api/command'
import { getApiErrorDetail, service } from '@/api/request'
import { FormDialog, useDialogRequest } from '@/shared/dialog'
import { actionLabel, type LedgerRow } from '../api/operations'

type Preview = {
  blocked_reason: string | null
  quantity: number | null
  item_name: string | null
  worker_name: string | null
  process_name: string | null
}
const effects: Record<string, string> = {
  stamp_input: '扣回本次投料，恢复可投料额度。',
  assignment_create: '解除本次派工，恢复原物料和加工进度。',
  repair_create: '取消返修派工，恢复待返修状态。',
  execution_complete: '撤回加工结算，恢复原派工物料。',
  direct_result_record: '恢复加工中状态，可重新录入或送检。',
  inspection_send: '撤回送检单，恢复送检前的物料。',
  inspection_receive: '恢复送检单待接收状态和在单物料。',
  quality_assignment_create: '解除质检工人绑定，恢复待派检状态。',
  inspection_result_record: '恢复待检验状态。',
  material_request_create: '取消本次领料申请。',
  material_move_receive: '恢复待接收状态和在单物料。',
  qc_direct_transfer_receive: '恢复回料单待接收状态。',
  sales_shipment_create: '取消本张销售出库单。',
  sales_shipment_confirm: '恢复库存，扣回本次交货量，出库单恢复待出库。',
}
const props = defineProps<{ operation: LedgerRow }>()
const emit = defineEmits<{ reversed: [] }>()
const submit = useCommand()
const start = useDialogRequest()
const path = '/operations/reversal'
const preview = ref<Preview>()
const error = ref('')
const visible = ref(false)
const reason = ref('')
const opening = ref(false)
let pending: Promise<void> | undefined

watch(() => props.operation, () => {
  preview.value = undefined
  error.value = ''
  pending = undefined
})

function check() {
  if (preview.value || pending) return pending
  const row = props.operation
  const signal = start()
  error.value = ''
  pending = service.get<Preview>(path, { params: { ledger_no: row.no }, signal })
    .then(({ data }) => { if (!signal.aborted && row === props.operation) preview.value = data })
    .catch(cause => {
      if (!signal.aborted && row === props.operation) error.value = getApiErrorDetail(cause)?.message || '检查失败，请重试'
    })
    .finally(() => { if (row === props.operation) pending = undefined })
  return pending
}

async function open() {
  if (opening.value) return
  opening.value = true
  await check()
  opening.value = false
  if (preview.value?.blocked_reason || error.value) {
    ElMessage.warning(preview.value?.blocked_reason || error.value)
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
  <ElButton v-if="!preview?.blocked_reason" link type="danger" :loading="opening" @click="open">撤回</ElButton>
  <FormDialog v-if="visible" :title="'撤回' + actionLabel(operation)" size="sm"
    :submit="reverse" :disabled="!reason.trim()" submit-text="确认撤回" success-message="操作已撤回"
    @success="emit('reversed')" @closed="visible = false">
    <ElDescriptions :column="1">
      <ElDescriptionsItem label="业务单号">{{ operation.record_no }}</ElDescriptionsItem>
      <ElDescriptionsItem label="流水号">{{ operation.no }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="preview?.item_name" label="物料">{{ preview.item_name }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="preview?.quantity" label="数量">{{ preview.quantity }} 件</ElDescriptionsItem>
      <ElDescriptionsItem v-if="preview?.worker_name" label="加工工人">{{ preview.worker_name }}</ElDescriptionsItem>
      <ElDescriptionsItem v-if="preview?.process_name" label="加工工艺">{{ preview.process_name }}</ElDescriptionsItem>
    </ElDescriptions>
    <ElAlert type="warning" :closable="false" :title="effects[operation.action_kind] || '撤回单据并恢复原物料。'" />
    <ElForm label-position="top" @submit.prevent>
      <ElFormItem label="撤回原因" required>
        <ElInput v-model="reason" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="填写撤回原因" />
      </ElFormItem>
    </ElForm>
  </FormDialog>
</template>
