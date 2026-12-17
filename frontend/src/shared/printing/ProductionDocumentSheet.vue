<script setup lang="ts">
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { computed, ref } from 'vue'
import DocumentQrCode from './DocumentQrCode.vue'
import { documentScanText } from './documentScanText'
const element = ref<HTMLElement>()
defineExpose({ element })
const props = defineProps<{
  title: string
  number?: string | null
  fields: [string, string | null, string?][]
  time?: string
  quality?: boolean
}>()
const displayedNumber = computed(() => props.number || '未出料')
</script>
<template>
  <article ref="element" class="production-document-sheet">
    <header>
      <div class="document-heading"><h1>{{ title }}</h1><p>单据编号：{{ displayedNumber }}</p></div>
      <DocumentQrCode v-if="number" class="document-qr" :text="documentScanText(number)" />
    </header>
    <table><tbody><tr v-for="[label, value, slotName] in fields" :key="label"><th>{{ label }}</th><td><slot :name="slotName || 'field'">{{ value || '—' }}</slot></td></tr></tbody></table>
    <slot name="details" />
    <p v-if="time" class="document-time">时间：{{ formatBusinessDateTime(time) }}</p>
    <footer v-if="!quality"><span>交出人：____________</span><span>接收人：____________</span></footer>
    <footer v-else><span>质检签字：____________</span><span>复核签字：____________</span></footer>
  </article>
</template>
<style scoped>
.production-document-sheet { color: #111; background: #fff; padding: 12px; font-family: Arial, 'Microsoft YaHei', sans-serif; }
header { --document-qr-size: 108px; display: grid; grid-template-columns: var(--document-qr-size) minmax(0, 1fr) var(--document-qr-size); align-items: center; gap: 8px; text-align: center; margin-bottom: 20px; }
.document-heading { grid-column: 2; min-width: 0; }
.document-qr { display: block; width: var(--document-qr-size); height: var(--document-qr-size); }
h1 { margin: 0 0 12px; font-size: 24px; overflow-wrap: anywhere; }
header p { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 14px; }
th, td { border: 1px solid #333; padding: 9px 12px; vertical-align: top; text-align: left; overflow-wrap: anywhere; white-space: pre-wrap; }
th { width: 110px; font-weight: 600; }
.production-document-sheet :deep(table > tbody > tr:nth-child(even) > :is(th, td)) {
  background-color: var(--erp-surface-muted);
  print-color-adjust: exact;
}
.document-time { margin: 16px 0 0; text-align: right; font-size: 13px; }
footer { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 24px; margin-top: 36px; font-size: 14px; break-inside: avoid; }
@media screen and (max-width: 560px) {
  header { grid-template-columns: minmax(0, 1fr) var(--document-qr-size); }
  .document-heading { grid-column: 1; }
  h1 { font-size: 20px; }
}
@media print {
  .production-document-sheet { padding: 0; }
  header { --document-qr-size: 38mm; break-after: avoid; break-inside: avoid; }
}
</style>
