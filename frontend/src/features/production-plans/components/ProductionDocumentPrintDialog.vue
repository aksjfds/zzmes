<script setup lang="ts">
import type { MaterialDocument } from '../api/materials'
import DeliveryNoteSheet from './DeliveryNoteSheet.vue'
import MaterialDocumentSheet from './MaterialDocumentSheet.vue'
import { useDialogRequest } from '@/shared/dialog'
import { showActionError } from '@/shared/feedback/actionMessage'
import { departmentNames } from '@/features/production-departments'
import { computed, nextTick, ref, watch } from 'vue'
import { service, getApiErrorDetail } from '@/api/request'
import { useAuthStore } from '@/stores/auth'
import DocumentQrCode from '@/shared/printing/DocumentQrCode.vue'
import { scanNumber } from '../handoffScanInput'
import { maxQrTextBytes } from '@/shared/printing/qrCode'
import { printElement } from '@/shared/printing/printElement'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { deliveryNote, shipmentStateLabels } from '../api/salesDispatch'
import { documentKinds, operationLabel, type DocumentData, type DocumentKind } from '../api/operations'

const props = defineProps<{ kind?: DocumentKind; number?: string }>()
const auth = useAuthStore()
const kind = ref<DocumentKind>(props.kind ?? 'assignment')
const number = ref(props.number ?? '')
const record = ref<DocumentData>()
const delivery = ref<ReturnType<typeof deliveryNote>>()
const material = ref<MaterialDocument>()
const sheet = ref<HTMLElement>()
const busy = ref(false)
const error = ref('')
const labels: Record<string, string> = {
  sender_name: '发货方', shipment_no: '出库单号', confirmed_at: '出库时间', dispatched_at: '发货时间',
  no: '单号', plan_no: '计划号', order_no: '客户单号', status: '状态', state: '状态',
  worker_code: '工人编号', processing_worker_code: '加工工人', process_code: '工艺', note: '备注',
  version: '版本', edition: '版号', product_code: '厂编', product_name: '产品', item_code: '物料编码', item_name: '物料',
  warehouse_code: '仓位', target_warehouse_code: '收货仓位', department_code: '部门',
  from_department_code: '发出部门', to_department_code: '接收部门', due_date: '交料日期',
  quantity: '数量', created_at: '创建时间', line_no: '行号', sent_at: '发出时间', received_at: '接收时间',
  items: '明细', lines: '收发明细', outputs: '检验产出', inputs: '投入物料', main_materials: '返修物料', extra_items: '补充物料',
  request_no: '申请单', result_type: '判定', customer_name: '客户名称', task_quantity: '任务数',
  assignment_no: '派工单', repair_no: '返修单', inspection_no: '送检单', inspection_result_no: '检验结果单',
  processing_record_no: '加工记录', quality_assignment_no: '派检单', inspector_worker_code: '质检工人',
  workshop_code: '车间', inspection_workshop_code: '检验车间', actual_work_hours: '实际工时', inspection_type: '送检类型',
  passed_quantity: '合格', repair_quantity: '返修', scrap_quantity: '报废', lost_quantity: '遗失',
  frozen: '冻结', published_at: '发布时间', completed_at: '完成时间', cancelled_at: '取消时间',
  workers: '工人', processes: '工艺', warehouses: '仓位', tasks: '任务', stocks: '物料',
  code: '编号', name: '名称', item_kind: '物料类型', part_code: '配件厂编',
}
const states: Record<string, string> = {
  main: '主流程质检', process: '过程质检', passed: '合格', repair: '返修', scrap: '报废', lost: '遗失', finished: '成品', part: '配件', assembly: '装配体',
  draft: '草稿', published: '已发布', completed: '已完成', cancelled: '已取消',
  received: '已接收', ...shipmentStateLabels,
}
function fields(row: Record<string, unknown>) {
  return Object.entries(row).filter(([key, value]) => Object.hasOwn(labels, key)
    && value != null && value !== '' && (!Array.isArray(value) || value.length))
}
const header = computed(() => Object.fromEntries(fields(record.value?.header ?? {}).filter(([key]) => key !== 'no')))
const context = computed(() => Object.fromEntries(fields(record.value?.context ?? {})))

function display(value: unknown, key = ''): string {
  if (Array.isArray(value)) return value.map(item => display(item)).filter(Boolean).join('、')
  if (value && typeof value === 'object') {
    return fields(value as Record<string, unknown>).map(([name, item]) => labels[name] + ' ' + display(item, name)).join(' · ')
  }
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (key.endsWith('department_code')) return departmentNames[String(value)] ?? String(value)
  if (key.endsWith('_at')) return formatBusinessDateTime(String(value))
  if (['status', 'state', 'item_kind', 'result_type', 'inspection_type'].includes(key)) return states[String(value)] ?? String(value)
  return String(value)
}
const scanCode = computed(() => {
  if (!record.value) return ''
  const code = record.value.kind + ':' + record.value.no
  return new TextEncoder().encode(code).length <= maxQrTextBytes ? code : ''
})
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
}

const start = useDialogRequest()
async function load(purpose: 'read' | 'print' | 'scan') {
  const signal = start()
  error.value = ''
  busy.value = true
  try {
    const no = number.value.trim()
    if (kind.value === 'inspection' || kind.value === 'material_move') {
      const response = await service.get<{ data: MaterialDocument }>('/material-documents/detail', {
        signal, params: { document_no: no, purpose },
      })
      if (signal.aborted) return
      material.value = response.data.data
    } else {
      const response = await service.get<{ data: DocumentData }>('/documents/detail', {
        signal, params: { kind: kind.value, number: no, purpose },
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
      if (sheet.value && !signal.aborted) await printElement(sheet.value, no)
    }
  } catch (cause) {
    if (!signal.aborted) {
      error.value = purpose === 'read'
        ? getApiErrorDetail(cause)?.message || '读取单据失败'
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
  <ElSpace wrap>
    <template v-if="!props.number">
      <ElSelect v-model="kind" :disabled="busy" style="width:160px">
        <ElOption v-for="(label,key) in documentKinds" :key="key" :label="label" :value="key" />
      </ElSelect>
      <ElInput v-model="number" style="width:280px" :disabled="busy" placeholder="输入或扫码后回车" @keyup.enter="scan" />
    </template>
    <ElButton :loading="busy" :disabled="!number.trim()" @click="load('read')">查询</ElButton>
    <ElButton v-if="auth.hasPermission('document:print')" :disabled="busy || !number.trim()" @click="load('print')">打印单据</ElButton>
  </ElSpace>
  <ElAlert v-if="error" type="error" :title="error" :closable="false" />
  <div v-if="material" ref="sheet">
    <MaterialDocumentSheet :document="material" />
  </div>
  <div v-else-if="delivery" ref="sheet">
    <DeliveryNoteSheet :note="delivery" />
  </div>
  <article v-else-if="record" ref="sheet">
    <DocumentQrCode v-if="scanCode" class="qr" :text="scanCode" />
    <h2>{{ documentKinds[record.kind] }} · {{ record.no }}</h2>
    <dl><template v-for="(value,key) in header" :key="key"><dt>{{ labels[key] ?? key }}</dt>
      <dd>{{ display(value, String(key)) }}</dd>
    </template></dl>
    <template v-for="(items,key) in record.sections" :key="key">
      <h3 v-if="items.length">{{ labels[key] ?? key }}</h3>
      <p v-for="(item,i) in items" :key="i">{{ display(item) }}</p>
    </template>
    <template v-if="Object.keys(context).length"><h3>关联信息</h3><p>{{ display(context) }}</p></template>
    <h3 v-if="record.events.length">操作记录</h3>
    <p v-for="event in record.events" :key="event.no">{{ formatBusinessDateTime(event.operated_at) }} · {{ event.actor_name || '—' }} · {{ operationLabel(event.action_kind) }}</p>
  </article>
</template>
<style scoped>
.qr { float: right; width: 128px; height: 128px; }
article { overflow-wrap: anywhere; line-height: 1.7; }
dl { display: grid; grid-template-columns: minmax(100px, 28%) 1fr; gap: 6px; }
dd { margin: 0; }
dt { font-weight: 600; }
p { border-bottom: 1px solid #ddd; padding: 6px 0; break-inside: avoid; }
</style>

