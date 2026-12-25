<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { showActionError } from '@/shared/feedback/actionMessage'
import { printElement } from '@/shared/printing/printElement'
import ProductionDocumentSheet from '@/shared/printing/ProductionDocumentSheet.vue'
import { downloadSample } from '@/playground/documents/sampleWorkbook'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { sampleGroups, sampleLabel } from './printSamples'

const samples = sampleGroups.flatMap(group => group.samples)
const selected = shallowRef(samples[0]!)
const position = computed(() => samples.findIndex(sample => sample.no === selected.value.no))
const pages = ref<HTMLElement>()
const printing = ref(false)

function download() {
  const sheet = selected.value
  downloadSample({
    title: sheet.title, filename: sheet.title + '-' + sheet.no,
    prefix: [[sheet.title], ['单号', sheet.no, '时间', formatBusinessDateTime(sheet.createdAt)], ...sheet.fields],
    columns: sheet.columns, lines: sheet.rows,
    footer: [
      ...(sheet.total != null ? [['合计', sheet.total]] : []),
      ['备注', sheet.note ?? ''], sheet.signatures,
    ],
  })
}

async function print(all: boolean) {
  if (!pages.value || printing.value) return
  const target = all ? pages.value : pages.value.querySelector<HTMLElement>('.current')
  if (!target) return
  printing.value = true
  try {
    await printElement(target, all ? '全部单据样张' : selected.value.no, 'stylesheet')
  } catch (error) {
    showActionError(error, '打印失败')
  } finally {
    printing.value = false
  }
}
</script>

<template>
  <main class="print-lab">
    <header class="toolbar">
      <div>
        <h1 class="erp-section-title">单据打印测试</h1>
        <span class="erp-muted">241 × 140 mm · 三联二等分 · 样张 {{ samples.length }} 张</span>
      </div>
      <div class="actions">
        <ElButton @click="download">导出 Excel</ElButton>
        <ElButton :disabled="printing" @click="print(true)">打印全部</ElButton>
        <ElButton type="primary" :disabled="printing" @click="print(false)">打印当前</ElButton>
      </div>
    </header>
    <div class="layout">
      <nav class="erp-surface" aria-label="单据目录">
        <section v-for="group in sampleGroups" :key="group.name">
          <h2 class="sample-group-title">{{ group.name }}</h2>
          <button v-for="sample in group.samples" :key="sample.no" :aria-current="sample.no === selected.no"
            @click="selected = sample">{{ sampleLabel(sample) }}</button>
        </section>
      </nav>
      <section class="preview">
        <div class="selector">
          <ElSelect v-model="selected" value-key="no" aria-label="选择单据">
            <ElOptionGroup v-for="group in sampleGroups" :key="group.name" :label="group.name">
              <ElOption v-for="sample in group.samples" :key="sample.no" :value="sample" :label="sampleLabel(sample)" />
            </ElOptionGroup>
          </ElSelect>
          <span class="erp-muted">{{ position + 1 }} / {{ samples.length }}</span>
        </div>
        <div ref="pages" class="pages">
          <div v-for="sample in samples" :key="sample.no" class="paper" :class="{ current: sample.no === selected.no }">
            <ProductionDocumentSheet :sheet="sample" />
          </div>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.print-lab { max-width: 1210px; margin: auto; padding: 24px; }
.toolbar, .selector { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.toolbar { margin-bottom: 20px; flex-wrap: wrap; }
.erp-muted { font-size: 14px; white-space: nowrap; }
.layout { display: grid; grid-template-columns: 225px minmax(0, 1fr); gap: 24px; align-items: start; }
nav { padding: 12px; position: sticky; top: 16px; max-height: calc(100vh - 32px); overflow: auto; }
nav button { display: block; text-align: left; color: inherit; padding: 6px 12px; font-size: 15px; width: 100%; border: 0; border-radius: 6px; background: none; cursor: pointer; }
nav button:hover { background: var(--erp-surface-sunken); }
nav button[aria-current="true"] { color: var(--erp-primary); background: var(--erp-primary-soft); font-weight: 600; }
nav button:focus-visible { box-shadow: inset 0 0 0 2px var(--erp-primary); }
.selector { display: none; margin-bottom: 16px; }
.preview { min-width: 0; }
@media screen {
  .paper:not(.current) { display: none; }
  .paper { max-width: 241mm; margin: auto; outline: 1px solid var(--erp-border); box-shadow: var(--erp-shadow-sm); }
}
@media screen and (max-width: 850px) {
  .print-lab { padding: 14px; }
  .layout { display: block; }
  nav { display: none; }
  .selector { display: flex; }
}
@media print {
  :global(html:has(.print-lab)), :global(body:has(.print-lab)), :global(#app:has(.print-lab)) {
    min-height: 0;
    height: auto;
  }
  :global(body:has(.print-lab) > :not(#app)) { display: none; }
  .print-lab, .pages, .paper { page: document-half; }
  .paper { width: 241mm; }
  .print-lab { padding: 0; }
  .layout { display: block; }
  .toolbar, nav, .selector, .print-lab .paper:not(.current) { display: none; }
  .pages > .paper + .paper { break-before: page; }
  .print-lab .pages > .paper { break-before: auto; }
}
</style>
