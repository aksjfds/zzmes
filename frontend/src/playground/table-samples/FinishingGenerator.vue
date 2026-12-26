<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'

const polishing = { '0': '无', C: '粗光', Q: '清光' }
const digit = (n: number) => n.toString(36).toUpperCase()
const textures = Array.from({ length: 36 }, (_, i) => i ? i + '号振纹' : '无')
const metals = ['1N金', '2N金', '3N金', '哑黑色', '亮黑色', '钌色', '古金色', '古银色', '仿金色', '浅金色', '原钢色', '枪色']
const colors = ['白色', '黑色', '红色']
const fields = [
  { label: '电镀', options: ['', ...metals] },
  { label: '滴胶', options: ['', ...colors] },
  { label: '填油', options: ['', ...colors] },
]

// 组合在字典中的位置就是两位编号。只追加，排序和搜索不参与编号分配。
const samples = [
  ['', '', ''],
  ...metals.map(value => [value, '', '']),
  ...colors.map(value => ['', value, '']),
  ['', '', '白色'], ['', '', '黑色'],
  ['1N金', '白色', ''], ['1N金', '黑色', ''], ['2N金', '白色', ''],
  ['2N金', '', '黑色'], ['3N金', '红色', '白色'],
]
const storageKey = 'zzmes.test.finishing.v1'
function readExtras(): string[][] {
  try {
    const rows = JSON.parse(localStorage.getItem(storageKey) ?? '[]')
    if (!Array.isArray(rows)) return []
    for (const row of rows) {
      if (Array.isArray(row) && row[0] === '钉色') row[0] = '钌色'
    }
    if (rows.every(row => Array.isArray(row) && row.length === 3 &&
      fields.every((field, i) => field.options.includes(row[i])))) return rows
  } catch { /* 浏览器禁用本地存储时仍可试算 */ }
  return []
}

const extras = ref(readExtras())
const polish = ref<keyof typeof polishing>('Q')
const texture = ref(2)
const effects = ref(['1N金', '黑色', ''])
const search = ref('')
const catalog = computed(() => [...samples, ...extras.value].map((values, i) => ({
  values, code: digit(i).padStart(2, '0'),
})))
const rows = computed(() => {
  const term = search.value.trim().toUpperCase()
  return catalog.value.filter(row => [row.code, ...row.values].some(v => v.toUpperCase().includes(term)))
})
const existing = computed(() => catalog.value.find(row => row.values.every((v, i) => effects.value[i] === v)))
const suffix = computed(() => existing.value?.code ?? digit(catalog.value.length).padStart(2, '0'))
const description = computed(() => [
  polish.value !== '0' && polishing[polish.value], texture.value && textures[texture.value],
  ...fields.map((field, i) => effects.value[i] && effects.value[i] + field.label),
].filter(Boolean).join(' + ') || '无表面处理')

function generate() {
  extras.value = readExtras()
  if (existing.value) return
  const next = [...extras.value, [...effects.value]]
  try {
    localStorage.setItem(storageKey, JSON.stringify(next))
    extras.value = next
    search.value = suffix.value
  } catch {
    ElMessage.warning('无法保存组合，请允许浏览器使用本地存储')
  }
}
function clear() {
  polish.value = '0'
  texture.value = 0
  effects.value = ['', '', '']
  search.value = ''
}
</script>

<template>
  <main class="generator">
    <DataTableCard class="code-card">
      <section class="preview" aria-live="polite">
        <div class="product-code">
          <span>Z8739-</span>
          <div><b>{{ polish }}</b>打磨</div>
          <div><b>{{ digit(texture) }}</b>振纹</div>
          <div><b>{{ suffix }}</b>外发组合</div>
          <span>-01 主体</span>
        </div>
        <strong>{{ description }}</strong>
        <ElButton v-if="!existing" type="primary" @click="generate">保存新组合 {{ suffix }}</ElButton>
      </section>
    </DataTableCard>
    <DataTableCard>
      <template #title>表面效果编码生成器</template>
      <template #actions><ElButton @click="clear">清空</ElButton></template>
      <ElForm label-position="top" @submit.prevent>
        <div class="pair">
          <ElFormItem label="打磨">
            <ElSelect v-model="polish" aria-label="打磨">
              <ElOption v-for="(label, key) in polishing" :key="key" :value="key" :label="key + ' · ' + label" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="振纹">
            <ElSelect v-model="texture" aria-label="振纹" filterable>
              <ElOption v-for="(label, i) in textures" :key="i" :value="i" :label="digit(i) + ' · ' + label" />
            </ElSelect>
          </ElFormItem>
        </div>
        <div class="triple">
          <ElFormItem v-for="(field, i) in fields" :key="field.label" :label="field.label">
            <ElSelect v-model="effects[i]" :aria-label="field.label" :empty-values="[null, undefined]">
              <ElOption v-for="option in field.options" :key="option" :value="option" :label="option || '无'" />
            </ElSelect>
          </ElFormItem>
        </div>
        <div class="erp-muted">电镀、滴胶和填油共用两位组合编号。新组合仅保存在当前浏览器。</div>
      </ElForm>
    </DataTableCard>
    <DataTableCard v-model:search="search" search-placeholder="编号 / 颜色">
      <template #title>外发组合</template>
      <template #summary><span class="erp-muted">共 {{ catalog.length }} 种</span></template>
      <ResizableTable width-key="test.finishing" stripe :data="rows" row-key="code" empty-text="没有匹配的组合">
        <ElTableColumn label="编号" prop="code" min-width="92" class-name="data-reference" />
        <ElTableColumn v-for="(field, i) in fields" :key="field.label" :label="field.label" min-width="100">
          <template #default="{ row }">{{ row.values[i] || '—' }}</template>
        </ElTableColumn>
        <ElTableColumn label="操作" fixed="right" width="90">
          <template #default="{ row }">
            <ElButton link type="primary" :disabled="existing?.code === row.code" @click="effects = [...row.values]">
              {{ existing?.code === row.code ? '已选' : '选用' }}
            </ElButton>
          </template>
        </ElTableColumn>
      </ResizableTable>
    </DataTableCard>
  </main>
</template>

<style scoped>
.generator { display: grid; grid-template-columns: minmax(0, 1fr); gap: 24px; padding-bottom: 24px; }
.pair, .triple { display: grid; gap: 16px; }
.pair { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.triple { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.generator .code-card { background: var(--erp-primary-soft); }
.preview { display: grid; justify-items: center; gap: 12px; text-align: center; }
.product-code { display: flex; gap: 8px; color: var(--erp-text-secondary); font-size: 13px; white-space: nowrap; }
.product-code span, .product-code b { font: 700 32px/58px monospace; color: var(--erp-text); }
.product-code b { display: block; min-width: 54px; margin-bottom: 6px; border-radius: 8px; background: var(--erp-surface); color: var(--erp-primary); }
.product-code div:last-of-type b { min-width: 104px; letter-spacing: .2em; padding-left: .2em; }
.preview strong { font-size: clamp(15px, 3.8vw, 20px); line-height: 1.5; text-wrap: balance; }
.erp-muted { font-size: 14px; color: var(--erp-text-secondary); }
@media (max-width: 600px) {
  .product-code { gap: 1vw; font-size: 11px; }
  .product-code span, .product-code b { font-size: 4.6vw; line-height: 2.2; }
  .product-code b { min-width: 9vw; }
  .product-code div:last-of-type b { min-width: 17vw; }
  .triple { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 12px; }
  .triple > :first-child { grid-column: 1 / -1; }
}
</style>
