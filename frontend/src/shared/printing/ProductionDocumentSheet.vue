<script setup lang="ts">
import { computed } from 'vue'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import DocumentQrCode from './DocumentQrCode.vue'
import type { PrintSheet } from './sheet'

const props = defineProps<{ sheet: PrintSheet }>()
const pages = computed(() => {
  const { rows, fields, total, note } = props.sheet
  const size = fields.length > 3 || total != null ? 2 : 3
  const count = Math.max(1, Math.ceil(rows.length / size))
  const sheets = Array.from({ length: count }, (_, i) => ({
    offset: i * size, rows: rows.slice(i * size, (i + 1) * size), note: '', total: i === count - 1 ? total : undefined,
  }))
  // 按纸张可用宽度保守预留每行 40 个全角字，续页保留单号和签字栏。
  const lines = note?.split(/\r?\n/).flatMap(line => line.match(/.{1,40}/gu) ?? ['']) ?? []
  const last = sheets[count - 1]!
  const available = Math.max(1, 6 - last.rows.length * 2 - (fields.length > 3 ? 1 : 0) - (total == null ? 0 : 2))
  last.note = lines.splice(0, available).join('\n')
  while (lines.length) sheets.push({ offset: rows.length, rows: [], note: lines.splice(0, 10).join('\n'), total: undefined })
  return sheets
})
</script>

<template>
  <div class="document-pages">
    <section v-for="(part, page) in pages" :key="page" class="document-paper">
      <article>
        <header>
          <div>
            <div v-if="sheet.no">单号　<b>{{ sheet.no }}</b></div>
            <b v-else>预览</b>
            <div>日期　{{ formatBusinessDateTime(sheet.createdAt).slice(0, 10) || '—' }}
              <span v-if="pages.length > 1">　{{ page + 1 }} / {{ pages.length }}</span></div>
          </div>
          <h1>{{ sheet.heading || sheet.title }}</h1>
          <DocumentQrCode v-if="sheet.qr" class="qr" :text="sheet.qr" />
        </header>
        <dl :class="{ paired: sheet.fields.length % 2 === 0 && sheet.fields.length < 6 }">
          <div v-for="[label, value] in sheet.fields" :key="label">
            <dt>{{ label }}</dt><dd>{{ value }}</dd>
          </div>
        </dl>
        <table v-if="part.rows.length || !page">
          <thead>
            <tr><th v-for="column in sheet.columns" :key="column">{{ column }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in part.rows" :key="index">
              <td v-for="(cell, i) in row" :key="i">
                <slot name="cell" :index="part.offset + index" :column="i" :value="cell">{{ cell }}</slot>
              </td>
            </tr>
          </tbody>
          <tfoot v-if="part.total != null">
            <tr><th :colspan="sheet.columns.length - 1">合计</th><th>{{ part.total }}</th></tr>
          </tfoot>
        </table>
        <slot v-if="$slots.note && page === pages.length - 1" name="note" />
        <div v-else-if="!$slots.note" class="note"><span>{{ page && !part.rows.length ? '备注（续）' : '备注' }}</span><div>{{ part.note }}</div></div>
        <footer>
          <span v-for="label in sheet.signatures" :key="label">{{ label }}</span>
        </footer>
      </article>
    </section>
  </div>
</template>

<style scoped>
.document-paper { container-type: inline-size; color: #111; background: white; }
@media screen {
  .document-paper { max-width: 241mm; margin: auto; outline: 1px solid var(--erp-border); }
  .document-dialog .document-paper { min-width: 660px; aspect-ratio: 241 / 140; overflow: auto; }
  .document-paper + .document-paper { margin-top: 16px; }
}
@page document-half { size: 241mm 140mm; margin: 0; }
@media print {
  .document-pages, .document-paper { page: document-half; width: 241mm; }
  .document-paper + .document-paper { break-before: page; }
  header, tr, footer { break-inside: avoid; }
}
/* 以整张纸为宽度基准，左右各预留 15 mm 走纸区。 */
article {
  box-sizing: border-box;
  min-height: 58cqw;
  overflow-wrap: anywhere;
  padding: 2.5cqw 6.23cqw 4.2cqw;
  display: flex;
  flex-direction: column;
  font: 1.68cqw/1.45 Arial, 'Microsoft YaHei', sans-serif;
  font-variant-numeric: tabular-nums;
  color: #111;
}
header {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  min-height: 11cqw;
  flex: none;
  border-bottom: .36cqw double;
  font-size: 1.56cqw;
  line-height: 1.8;
}
h1 { font-size: 3.1cqw; letter-spacing: .15em; margin: 0; }
.qr { width: 10.5cqw; height: 10.5cqw; justify-self: end; }
dl { display: grid; grid-template-columns: repeat(3, 1fr); gap: .8cqw 1cqw; margin: 1.8cqw 0; }
.paired { grid-template-columns: repeat(2, 1fr); }
dl div, .note { display: flex; gap: 1.2cqw; }
dt, .note span { flex: none; }
dd { margin: 0; font-weight: 600; }
table { width: 100%; border-collapse: collapse; text-align: center; }
th, td { border: .14cqw solid; padding: .9cqw .6cqw; }
th { background: #f2f3f4; font-size: 1.58cqw; }
td { height: 5.4cqw; }
.note { border: .14cqw solid; padding: 1.2cqw; min-height: 6.4cqw; white-space: pre-wrap; }
table + .note { border-top: 0; }
footer { display: flex; margin-top: auto; padding-top: .6cqw; justify-content: space-between; }
footer span { display: flex; gap: 1cqw; }
footer span::after { content: ''; width: 16cqw; border-bottom: .13cqw solid; }
</style>
