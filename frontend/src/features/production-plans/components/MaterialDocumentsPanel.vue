<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { computed, inject, ref, watch } from 'vue'
import { DocumentDialog } from '@/shared/dialog'
import { useAuthStore } from '@/stores/auth'
import { HANDOFF_LIST_PERMISSIONS } from '@/permission/constants'
import { useCommand } from '@/api/command'
import { scannedHandoff } from '../useHandoffScanner'
import type { MaterialDocument } from '../api/materials'
import { ordinaryKinds, qcKinds, kindLabels } from '../materialStatus'
import MaterialDocumentSheet from './MaterialDocumentSheet.vue'
import MaterialDocumentCards from './MaterialDocumentCards.vue'
import ProductionDocumentPrintDialog from './ProductionDocumentPrintDialog.vue'

const props = defineProps<{ includeQc: boolean; includeSales: boolean }>()
const auth = useAuthStore()
const submit = useCommand()
const canReadOrdinary = computed(() => auth.hasPermission(HANDOFF_LIST_PERMISSIONS))
const canRead = computed(() => canReadOrdinary.value || props.includeQc || props.includeSales)
const kinds = computed(() => ({
  ...(canReadOrdinary.value && ordinaryKinds),
  ...(props.includeQc && qcKinds),
  ...(props.includeSales && { sales_shipment: '销售出库' }),
}))
const cards = ref<InstanceType<typeof MaterialDocumentCards>>()
const viewing = ref<MaterialDocument>()
function refresh() {
  void cards.value?.refresh()
}

const sending = ref<MaterialDocument>()
const receiving = ref<MaterialDocument>()
const quantities = ref<(number | undefined)[]>([])
const note = ref('')

function sendDocument() {
  const row = sending.value
  if (!row?.can_send || row.state !== 'unsent') return false
  return submit('post', '/material-documents/actions', { action: 'send' }, { document_no: row.no })
}

function openReceipt(row: MaterialDocument) {
  if (!row.can_confirm || row.state !== 'pending') return
  quantities.value = row.lines.map(line => line.quantity)
  note.value = ''
  receiving.value = row
}

const scanned = inject(scannedHandoff, undefined)
if (scanned) {
  watch(scanned, row => {
    if (!row) return
    scanned.value = undefined
    if (row.state === 'pending' && row.can_confirm) openReceipt(row)
    else viewing.value = row
  }, { immediate: true })
}

function receiptIssue(index: number, expected: number) {
  const count = quantities.value[index]
  return quantityIssue('实收数量', count, 0)
    || (count != null && count > expected ? `实收数量不能超过应收数 ${expected} 件` : '')
}

const receiptTotals = computed(() => {
  const row = receiving.value
  if (!row) return
  let received = 0
  let lost = 0
  for (const [index, line] of row.lines.entries()) {
    const count = quantities.value[index]
    const issue = receiptIssue(index, line.quantity)
    if (count == null || issue) return { error: `第 ${line.line_no} 行，${issue}` }
    received += count
    lost += line.quantity - count
  }
  return { received, lost }
})
const receiptError = computed(() => {
  const totals = receiptTotals.value
  if (!totals) return ''
  if (totals.error) return totals.error
  if (!totals.received) return '整单至少实收 1 件'
  if (totals.lost && !note.value.trim()) return '请在备注中填写少收原因'
  return ''
})

function receiveDocument() {
  const row = receiving.value
  if (!row?.can_confirm || row.state !== 'pending' || receiptError.value) return false
  const payload = {
    lines: row.lines.map((line, index) => ({ line_no: line.line_no, quantity: quantities.value[index] })),
    note: note.value.trim() || null,
  }
  if (row.document_type === 'inspection') {
    return submit('post', '/quality/inspections/receive', payload, { inspection_no: row.no })
  }
  if (['passed_transfer', 'repair_transfer'].includes(row.document_type)) {
    return submit('post', '/quality/result-transfers/receive', payload, { move_no: row.no })
  }
  return submit('post', '/material-documents/actions', { action: 'confirm', ...payload }, { document_no: row.no })
}

const cancelling = ref<MaterialDocument>()
const reason = ref('')

function cancelDocument() {
  const row = cancelling.value
  if (!row?.can_cancel) return false
  return submit('post', '/material-documents/actions', { action: 'cancel', reason: reason.value.trim() }, { document_no: row.no })
}

</script>
<template>
  <DocumentDialog v-if="sending" :title="'确认发出 · ' + kindLabels[sending.document_type] + '单'" cancel-text="返回"
    :submit="sendDocument" submit-text="发出"
    :success-message="kindLabels[sending.document_type] + '单已发出 · ' + sending.no"
    @success="refresh" @closed="sending = undefined">
    <ElAlert v-if="sending.lines.some(line => line.frozen)" type="warning" :closable="false" title="计划明细已冻结，本单可继续办理" />
    <MaterialDocumentSheet :document="sending" />
  </DocumentDialog>
  <DocumentDialog v-if="receiving" :title="'确认接收 · ' + kindLabels[receiving.document_type] + '单'" cancel-text="返回"
    :submit="receiveDocument" :disabled="!!receiptError" submit-text="确认接收"
    :success-message="kindLabels[receiving.document_type] + '单已接收 · ' + receiving.no"
    @success="refresh" @closed="receiving = undefined">
    <ElAlert v-if="receiving.lines.some(line => line.frozen)" type="warning" :closable="false" title="计划明细已冻结，本单可继续办理" />
    <MaterialDocumentSheet :document="receiving" class="receipt-sheet">
      <template #received="{ line, index }">
        <!-- 由接收表单校验原值，避免输入框自动截断或取整后直接提交。 -->
        <ElInputNumber v-model="quantities[index]" class="receipt-quantity" :controls="false"
          :aria-label="line.item_code + ' 实收数量'" :aria-invalid="!!receiptIssue(index, line.quantity)" />
      </template>
      <template #lost="{ line, index }">
        <template v-if="receiptIssue(index, line.quantity)">—</template>
        <ElText v-else-if="quantities[index] !== line.quantity" type="warning">{{ line.quantity - quantities[index]! }}</ElText>
        <template v-else>0</template>
      </template>
      <template #note>
        <ElForm class="receipt-note" @submit.prevent>
          <ElFormItem label="接收备注" :required="!!receiptTotals?.lost">
            <ElInput v-model="note" type="textarea" :autosize="{ minRows: 2, maxRows: 4 }" maxlength="1000" show-word-limit
              :placeholder="receiptTotals?.lost ? '请填写少收原因' : '选填'" />
          </ElFormItem>
        </ElForm>
      </template>
    </MaterialDocumentSheet>
    <template v-if="receiptError || receiptTotals?.lost" #operation>
      <ElAlert v-if="receiptTotals?.lost" type="warning" :closable="false" show-icon
        :title="'确认后，差额 ' + receiptTotals.lost + ' 件将记为遗失'" />
      <ElText v-if="receiptError" type="danger" role="alert">{{ receiptError }}</ElText>
    </template>
    <template #leading>
      <strong v-if="receiptTotals && !receiptTotals.error">实收 {{ receiptTotals.received }} 件 · 遗失 {{ receiptTotals.lost }} 件</strong>
    </template>
  </DocumentDialog>
  <DocumentDialog v-if="cancelling" :title="'取消单据 · ' + kindLabels[cancelling.document_type] + '单'"
    :submit="cancelDocument" :disabled="!reason.trim()" submit-text="确认取消" cancel-text="返回"
    success-message="单据已取消，物料已恢复" @success="refresh" @closed="cancelling = undefined; reason = ''">
    <ElAlert v-if="cancelling.lines.some(line => line.frozen)" type="warning" :closable="false" title="计划明细已冻结，本单可继续办理" />
    <MaterialDocumentSheet :document="cancelling" />
    <template #operation>
      <ElForm label-position="top" @submit.prevent>
        <ElFormItem label="取消原因" required>
          <ElInput v-model="reason" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="请输入取消原因" />
        </ElFormItem>
      </ElForm>
    </template>
  </DocumentDialog>
  <ProductionDocumentPrintDialog v-if="viewing" :title="kindLabels[viewing.document_type] + '单'" @closed="viewing = undefined"
    :kind="viewing.document_type === 'inspection' ? 'inspection' : 'material_move'" :number="viewing.no" />
  <MaterialDocumentCards v-if="canRead" ref="cards" :include-qc="includeQc" :include-sales="includeSales" :kinds="kinds"
    @view="viewing = $event" @send="sending = $event" @receive="openReceipt" @cancel="cancelling = $event" />
</template>

<style scoped>
.receipt-quantity { width: clamp(76px, 13cqw, 112px); }
.receipt-quantity[aria-invalid="true"] :deep(.el-input__wrapper) { box-shadow: 0 0 0 1px var(--erp-danger) inset; }
.receipt-sheet :deep(.el-input-number.is-without-controls .el-input__wrapper) { padding-inline: 5px; }
@container (max-width: 700px) {
  .receipt-sheet :deep(article) { padding-inline: 2cqw; font-size: 12px; }
  .receipt-sheet :deep(th), .receipt-sheet :deep(header) { font-size: 12px; }
  .receipt-sheet :deep(h1) { font-size: max(16px, 3.1cqw); }
  .receipt-sheet :deep(.qr) { min-width: 48px; min-height: 48px; }
}
.receipt-note { padding: 12px 0; }
.receipt-note :deep(.el-form-item) { margin-bottom: 0; }
</style>
