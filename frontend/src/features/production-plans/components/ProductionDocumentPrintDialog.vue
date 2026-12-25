<script setup lang="ts">
import type { MaterialDocument } from '../api/materials'
import BusinessDocumentSheet from './BusinessDocumentSheet.vue'
import DeliveryNoteSheet from './DeliveryNoteSheet.vue'
import MaterialDocumentSheet from './MaterialDocumentSheet.vue'
import { DocumentDialog, useDialogRequest } from '@/shared/dialog'
import { errorMessage, showActionError } from '@/shared/feedback/actionMessage'
import { nextTick, ref, watch } from 'vue'
import { service } from '@/api/request'
import { useAuthStore } from '@/stores/auth'
import { scanNumber } from '../handoffScanInput'
import { printElement } from '@/shared/printing/printElement'
import { deliveryNote } from '../api/salesDispatch'
import { assignmentLabel, documentKinds, type DocumentData, type DocumentKind } from '../api/operations'
import { assignmentTitle } from './businessSheet'

const props = defineProps<{ title: string; kind?: DocumentKind; number?: string }>()
const auth = useAuthStore()
const kind = ref<DocumentKind>(props.kind ?? 'assignment')
const number = ref(props.number ?? '')
const record = ref<DocumentData>()
const delivery = ref<ReturnType<typeof deliveryNote>>()
const material = ref<MaterialDocument>()
const sheet = ref<HTMLElement>()
const busy = ref(false)
const error = ref('')
function scan() {
  const text = number.value.trim()
  const documentNo = scanNumber(text)
  if (documentNo) {
    kind.value = documentNo.startsWith('I-') ? 'inspection' : 'material_move'
    number.value = documentNo
    void load('scan')
    return
  }
  const separator = text.indexOf(':')
  const prefix = text.slice(0, separator)
  if (separator > 0 && Object.hasOwn(documentKinds, prefix)) {
    kind.value = prefix as DocumentKind
    number.value = text.slice(separator + 1)
  }
  if (number.value.trim()) void load('scan')
  else error.value = '请输入单号或扫描单据二维码'
}

const start = useDialogRequest()
async function load(purpose: 'read' | 'print' | 'scan') {
  const dialogLookup = purpose === 'read'
  const signal = start()
  error.value = ''
  busy.value = true
  try {
    const no = number.value.trim()
    if (kind.value === 'inspection' || kind.value === 'material_move') {
      const response = await service.get<{ data: MaterialDocument }>('/material-documents/detail', {
        signal, dialogLookup, params: { document_no: no, purpose },
      })
      if (signal.aborted) return
      material.value = response.data.data
    } else {
      const response = await service.get<{ data: DocumentData }>('/documents/detail', {
        signal, dialogLookup, params: { kind: kind.value, number: no, purpose },
      })
      if (signal.aborted) return
      const data = response.data.data
      if (data.kind !== kind.value) throw new Error('单据类型不匹配')
      if (data.kind === 'sales_shipment') {
        delivery.value = undefined
        delivery.value = deliveryNote(data)
      } else {
        record.value = data
      }
    }
    if (purpose === 'print') {
      await nextTick()
      if (signal.aborted) return
      if (!sheet.value) throw new Error('单据尚未加载完成，请稍后重试')
      await printElement(sheet.value, no, 'stylesheet')
    }
  } catch (cause) {
    if (!signal.aborted) {
      error.value = purpose === 'read'
        ? errorMessage(cause, '读取单据失败')
        : showActionError(cause, purpose === 'print' ? '打印单据失败' : '扫码读取单据失败')
    }
  } finally { if (!signal.aborted) busy.value = false }
}
watch([kind, number], () => {
  record.value = undefined
  delivery.value = undefined
  material.value = undefined
  error.value = ''
}, { flush: 'sync' })
watch(() => [props.kind, props.number], () => {
  if (props.kind && props.number) {
    kind.value = props.kind
    number.value = props.number
    void load('read')
  }
}, { immediate: true })
</script>
<template>
  <DocumentDialog :title="record?.kind === 'assignment' ? assignmentTitle(record) : title">
    <template #leading>
      <div class="document-tools">
        <div v-if="!props.number" class="document-lookup">
          <ElSelect v-model="kind" :disabled="busy">
            <ElOption v-for="(label,key) in documentKinds" :key="key"
              :label="key === 'assignment' ? assignmentLabel(auth.user?.department_code) : label" :value="key" />
          </ElSelect>
          <ElInput v-model="number" :disabled="busy" placeholder="输入或扫码后回车" @keyup.enter="scan" />
        </div>
        <ElButton type="primary" v-if="auth.hasPermission('document:print')" :disabled="busy || !number.trim()" @click="load('print')">打印单据</ElButton>
      </div>
    </template>
    <ElAlert v-if="error" type="error" :title="error" :closable="false" />
    <div v-if="material" ref="sheet">
      <MaterialDocumentSheet :document="material" />
    </div>
    <div v-else-if="delivery" ref="sheet">
      <DeliveryNoteSheet :note="delivery" />
    </div>
    <div v-else-if="record" ref="sheet">
      <BusinessDocumentSheet :record="record" />
    </div>
  </DocumentDialog>
</template>

<style scoped>
.document-tools { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; max-width: 100%; }
.document-lookup { display: grid; grid-template-columns: minmax(0, 4fr) minmax(0, 7fr); width: min(448px, 100%); gap: 8px; }
</style>
