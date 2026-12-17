<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { DetailDialog, FormDialog } from '@/shared/dialog'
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

const receiptTotals = computed(() => {
  const row = receiving.value
  if (!row) return
  let received = 0
  let lost = 0
  for (const [index, line] of row.lines.entries()) {
    const count = quantities.value[index]
    if (count == null || !Number.isSafeInteger(count) || count < 0 || count > line.quantity) return
    received += count
    lost += line.quantity - count
  }
  return { received, lost }
})
const receiptError = computed(() => {
  const totals = receiptTotals.value
  if (!totals) return '实收须为整数，范围为 0 至应收数'
  if (!totals.received) return '整单至少实收 1 件'
  if (totals.lost && !note.value.trim()) return '少收须填备注'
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
  <FormDialog v-if="sending" title="确认发出" size="md" cancel-text="返回"
    :submit="sendDocument" submit-text="发出"
    :success-message="kindLabels[sending.document_type] + '单已发出 · ' + sending.no"
    @success="refresh" @closed="sending = undefined">
    <MaterialDocumentSheet mode="send" :document="sending" />
  </FormDialog>
  <FormDialog v-if="receiving" title="确认接收" size="md" cancel-text="返回"
    :submit="receiveDocument" :disabled="!!receiptError" submit-text="确认接收"
    :success-message="kindLabels[receiving.document_type] + '单已接收 · ' + receiving.no"
    @success="refresh" @closed="receiving = undefined">
    <MaterialDocumentSheet mode="receive" :document="receiving" v-model:quantities="quantities" v-model:note="note" />
    <ElAlert v-if="receiptTotals?.lost" type="warning" :closable="false" show-icon
      :title="'确认后，差额 ' + receiptTotals.lost + ' 件将记为遗失，请填写备注。'" />
    <ElText v-if="receiptError" type="danger" role="alert">{{ receiptError }}</ElText>
    <template #leading>
      <strong v-if="receiptTotals">实收 {{ receiptTotals.received }} 件 · 遗失 {{ receiptTotals.lost }} 件</strong>
    </template>
  </FormDialog>
  <FormDialog v-if="cancelling" title="取消单据" size="md"
    :submit="cancelDocument" :disabled="!reason.trim()" submit-text="确认取消" cancel-text="返回"
    success-message="单据已取消，物料已恢复" @success="refresh" @closed="cancelling = undefined; reason = ''">
    <MaterialDocumentSheet mode="cancel" :document="cancelling" v-model:note="reason" />
  </FormDialog>
  <DetailDialog v-if="viewing" :title="kindLabels[viewing.document_type] + '单'" size="md" @closed="viewing = undefined">
    <ProductionDocumentPrintDialog :kind="viewing.document_type === 'inspection' ? 'inspection' : 'material_move'"
      :number="viewing.no" />
  </DetailDialog>
  <MaterialDocumentCards v-if="canRead" ref="cards" :include-qc="includeQc" :include-sales="includeSales" :kinds="kinds"
    @view="viewing = $event" @send="sending = $event" @receive="openReceipt" @cancel="cancelling = $event" />
</template>
