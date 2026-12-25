<script setup lang="ts">
import { computed, ref } from 'vue'
import PracticeGuide from '@/shared/practice/PracticeGuide.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { BaseDialog, DialogFieldGrid, DialogSummary, DialogQuantity } from '@/shared/dialog'
import ProductionDocumentSheet from '@/shared/printing/ProductionDocumentSheet.vue'
import { exerciseSession } from './simulation'
import { documentFor } from './paper'
import StockPicker from './StockPicker.vue'
import type { Lesson } from './model'

const { lesson } = defineProps<{ lesson: Lesson }>()
defineEmits<{ exit: []; restart: [] }>()
const tab = ref('start')
const expanded = ref(false)
const opened = ref(false)
const preview = ref(false)
const values = ref<(string | number | undefined)[]>([])
const result = ref('')
const summary = ref<Record<string, string | number>>({})
const submit = exerciseSession(lesson)
const paper = documentFor(lesson)
const direct = paper && !lesson.incoming && !lesson.fields.length
const outgoing = paper && !lesson.incoming && !direct
const receipt = lesson.incoming && lesson.action === '确认接收'
const inline = (i: number) => receipt && i < (paper?.rows.length ?? 0)
const confirm = lesson.confirm ?? (outgoing || direct ? '确认发出' : '保存')
const sequence = ref<string[]>([])
const route = lesson.fields.find(f => f.widget === 'route')
const graph = lesson.fields.find(f => f.widget === 'graph')
const mismatch = computed(() => lesson.fields.findIndex((field,i) => values.value[i] !== field.value))
const steps = [
  { target: 'tab', text: '进入「' + lesson.tab + '」。' },
  ...(lesson.expanded ? [{ target: 'expand', selector: '.practice .el-table__expand-icon', text: '展开一级行，查看明细。' }] : []),
  { target: 'open', text: '点击「' + lesson.action + '」，核对' + (lesson.incoming ? '单据和接收方。' : '练习任务。') },
  ...lesson.fields.map((field,i) => ({
    target: 'field' + i, text: field.help || (field.widget === 'graph' ? '按顺序点击节点，组成 ' :
      field.widget === 'route' ? '用上移、下移调整为 ' : field.widget === 'stock' ? '打开库存并依次选择同厂编的 ' :
        field.choices ? '请选择' + field.label + ' ' : '请在「' + field.label + '」填入 ') + field.value + '。',
  })),
  ...(outgoing ? [{ target: 'preview', text: '点击「预览」，检查单据上的数量和去向。' }] : []),
  { target: 'confirm', text: (paper ? '核对' + paper.title + '，' : '核对信息，') + '点击「' + confirm + '」。' },
]
const target = computed(() => {
  if (tab.value === 'start') return 'tab'
  if (lesson.expanded && !expanded.value) return 'expand'
  if (!opened.value) return 'open'
  if (mismatch.value >= 0) return 'field' + mismatch.value
  return outgoing && !preview.value ? 'preview' : 'confirm'
})
const index = computed(() => steps.findIndex(s => s.target === target.value))
const hint = computed(() => {
  const i = mismatch.value
  if (!opened.value || i < 0 || values.value[i] == null || values.value[i] === '') return ''
  const field = lesson.fields[i]!
  if (!field.choices && String(field.value).startsWith(String(values.value[i]))) return ''
  return '请核对' + field.label + '，本次练习需要 ' + field.value + '。'
})
function numeric(i: number) {
  const n = values.value[i]
  return typeof n === 'number' ? n : undefined
}
function open() {
  values.value = []
  preview.value = !!direct
  sequence.value = route ? String(route.value).split(' → ').reverse() : []
  opened.value = true
}
function change(i: number, node?: string) {
  if (!node) sequence.value.reverse()
  else if (sequence.value.includes(node)) sequence.value = [node]
  else sequence.value.push(node)
  values.value[i] = sequence.value.join(' → ')
}
async function finish() {
  if (target.value !== 'confirm' || result.value) return
  const receipt = await submit(values.value)
  summary.value = receipt.details
  result.value = receipt.summary
  opened.value = false
}
const bom = computed(() => [
  { name: '主体', usage: 1, available: 80 }, { name: '过桥', usage: 2, available: 160 },
].map(row => ({ ...row, amount: row.usage * Number(values.value[1] ?? 0) })))
</script>

<template>
  <PracticeGuide :title="lesson.title" :steps="steps" :index="index" :hint="hint" :result="result"
    @exit="$emit('exit')" @restart="$emit('restart')">
    <ElTabs v-model="tab">
      <ElTabPane name="start" label="练习任务" :disabled="!!result">
        <DataTableCard>
          <template #title>{{ lesson.title }}</template>
          <DialogSummary :items="lesson.record" />
          <p>本次使用模拟数据，操作不会影响正式业务。</p>
        </DataTableCard>
      </ElTabPane>
      <ElTabPane name="task" lazy>
        <template #label><span data-practice="tab">{{ lesson.tab }}</span></template>
        <DataTableCard>
          <template #title>{{ lesson.incoming ? paper?.title ?? '销售出库单' : lesson.tab }}</template>
          <template v-if="lesson.header && !result" #actions>
            <ElButton type="primary" data-practice="open" @click="open">{{ lesson.action }}</ElButton>
          </template>
          <template v-if="result">
            <DialogSummary v-if="Object.keys(summary).length" :items="summary" />
            <ElAlert v-else :title="result" type="success" :closable="false" show-icon />
          </template>
          <template v-else-if="lesson.incoming">
            <DialogSummary :items="lesson.record" />
            <ElButton type="primary" data-practice="open" @click="open">{{ lesson.action }}</ElButton>
          </template>
          <ElTable v-else :data="[lesson.record]" border @expand-change="(_: unknown, rows: unknown[]) => expanded = !!rows.length">
            <ElTableColumn v-if="lesson.expanded" type="expand" width="52">
              <template #default>
                <div class="work-detail"><DialogSummary :items="lesson.record" />
                  <ElButton link type="primary" data-practice="open" @click="open">{{ lesson.action }}</ElButton>
                </div>
              </template>
            </ElTableColumn>
            <ElTableColumn v-for="(_, key) in lesson.record" :key="key" :label="String(key)" :prop="String(key)" min-width="115" />
            <ElTableColumn v-if="!lesson.header && !lesson.expanded" label="操作" width="145" fixed="right">
              <template #default><ElButton link type="primary" data-practice="open" @click="open">{{ lesson.action }}</ElButton></template>
            </ElTableColumn>
          </ElTable>
        </DataTableCard>
      </ElTabPane>
    </ElTabs>

    <BaseDialog v-model="opened" autofocus :size="paper && (lesson.incoming || preview) ? 'lg' : 'md'"
      :title="preview ? paper?.title : lesson.title" :class="{ 'document-dialog': preview || lesson.incoming }"
      :back="preview && !direct ? () => preview = false : undefined" :cancel-text="preview && !direct ? '返回修改' : '取消'">
      <ProductionDocumentSheet v-if="paper && (lesson.incoming || preview)" :sheet="paper">
        <template #cell="{ index: row, column, value }">
          <ElInputNumber v-if="receipt && paper.columns[column] === '实收数量'" :data-practice="'field' + row"
            :aria-label="lesson.fields[row]?.label" style="width:100%" :controls="false"
            :model-value="numeric(row)" @update:model-value="values[row] = $event" />
          <template v-else-if="receipt && paper.columns[column] === '遗失数量' && numeric(row) != null">
            {{ Math.max(0, Number(paper.rows[row]?.[column - 2]) - Number(values[row])) }}
          </template>
          <template v-else>{{ value }}</template>
        </template>
      </ProductionDocumentSheet>
      <DialogSummary v-else :items="lesson.record" />
      <ElText v-if="lesson.effect === 'print'" type="info">练习不会发送打印任务。</ElText>
      <ElForm class="practice-fields" v-if="!preview && lesson.fields.some((_,i) => !inline(i))" label-position="top" @submit.prevent>
        <DialogFieldGrid>
          <ElFormItem v-for="(f,i) in lesson.fields" v-show="!inline(i)" :key="i" :label="f.label" required
            :data-practice="inline(i) || f.widget === 'stock' ? undefined : 'field' + i">
            <template v-if="inline(i)" />
            <StockPicker v-else-if="f.widget === 'stock'" v-model="values[i]" />
            <div v-else-if="f.widget === 'graph' || f.widget === 'route'" class="sequence">
              <template v-if="graph">
                <ElButton v-for="name in ['线检','冲压','入库']" :key="name" @click="change(i,name)">{{ name }}</ElButton>
                <ElButton link @click="sequence = []; values[i] = ''">重置</ElButton>
              </template>
              <div>{{ sequence.join(' → ') }}</div>
              <template v-if="route">
                <ElButton link type="primary" @click="change(i)">第二道上移</ElButton>
                <ElButton link type="primary" @click="change(i)">第一道下移</ElButton>
              </template>
            </div>
            <ElSelect v-else-if="f.choices" v-model="values[i]" :placeholder="'选择' + f.label">
              <ElOption v-for="option in f.choices" :key="option" :label="option" :value="option" />
            </ElSelect>
            <ElDatePicker v-else-if="f.widget === 'date'" v-model="values[i]" type="date" value-format="YYYY-MM-DD" />
            <ElInputNumber v-else-if="typeof f.value === 'number' && !Number.isInteger(f.value)"
              :model-value="numeric(i)" :min="0" :precision="2" @update:model-value="values[i] = $event" />
            <DialogQuantity v-else-if="typeof f.value === 'number'" :model-value="numeric(i)"
              :label="f.label" :min="0" :max="Math.max(f.value, 100)" @update:model-value="values[i] = $event" />
            <ElInput v-else v-model="values[i]" :placeholder="'输入' + f.label" />
          </ElFormItem>
        </DialogFieldGrid>
      </ElForm>
      <ElTable v-if="lesson.effect === 'bom'" :data="bom">
        <ElTableColumn prop="name" label="配件" /><ElTableColumn prop="usage" label="单套用量" />
        <ElTableColumn prop="available" label="可用数量" /><ElTableColumn prop="amount" label="投入数量" />
      </ElTable>
      <template #footer>
        <ElButton v-if="outgoing && !preview" type="primary" data-practice="preview" :disabled="mismatch >= 0" @click="preview = true">预览</ElButton>
        <ElButton v-else type="primary" data-practice="confirm" :disabled="mismatch >= 0" @click="finish">{{ confirm }}</ElButton>
      </template>
    </BaseDialog>
  </PracticeGuide>
</template>

<style scoped>
.practice-fields { container-type: inline-size; }
.work-detail { padding: 12px 24px; }
.sequence { width: 100%; }
.el-form, .el-table { margin-top: 16px; }
</style>
