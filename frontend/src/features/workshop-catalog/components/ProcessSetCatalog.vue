<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getApiErrorDetail } from '@/api/request'
import { DetailDialog, StepDialog, useDialogRequest } from '@/shared/dialog'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { queryProcessSets, type ProcessSetRecord, type SetScope } from '../processSets'
import ProcessSetCreator from './ProcessSetCreator.vue'

const props = defineProps<{ departmentCode: string; scopes: SetScope[]; canCreate: boolean }>()
const keyword = ref('')
const rows = ref<ProcessSetRecord[]>([])
const page = ref(1)
const cursors = ref<(number | undefined)[]>([undefined])
const loading = ref(false)
const error = ref('')
const selected = ref<ProcessSetRecord>()
const creating = ref(false)
const saving = ref(false)
const creator = ref<InstanceType<typeof ProcessSetCreator>>()
const preview = computed(() => !!creator.value?.preview)
const startRequest = useDialogRequest()

function scopeLabel(row: ProcessSetRecord) {
  return props.scopes.find(scope => scope.kind === row.scope_kind && scope.code === row.scope_code)?.label
}

function processNames(row: ProcessSetRecord) {
  return row.members.map(member => member.process_name).join('、')
}

async function load(pageNumber: number, signal = startRequest()) {
  loading.value = true
  error.value = ''
  try {
    const result = await queryProcessSets(keyword.value.trim(), cursors.value[pageNumber - 1], signal)
    if (signal.aborted) return
    rows.value = result.data
    page.value = pageNumber
    cursors.value.length = pageNumber
    if (result.next_before_id != null) cursors.value.push(result.next_before_id)
  } catch (cause) {
    if (!signal.aborted) error.value = getApiErrorDetail(cause)?.message || '集合加载失败'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}

watch(keyword, (_, previous, onCleanup) => {
  rows.value = []
  cursors.value = [undefined]
  page.value = 1
  if (previous === undefined || !keyword.value) {
    void load(1)
    return
  }
  const signal = startRequest()
  loading.value = true
  error.value = ''
  const timer = setTimeout(() => load(1, signal), 250)
  onCleanup(() => clearTimeout(timer))
}, { immediate: true })

function created() {
  creating.value = false
  if (keyword.value) keyword.value = ''
  else void load(1)
}
</script>

<template>
  <DataTableCard v-model:search="keyword" search-placeholder="厂编、品名、版本或工艺"
    :search-maxlength="200" :search-loading="loading">
    <template #title>工艺集合</template>
    <template #actions>
      <ElButton :loading="loading" @click="load(1)">刷新</ElButton>
      <ElButton v-if="canCreate" type="primary" @click="creating = true">新建集合</ElButton>
    </template>
    <LoadErrorAlert :message="error" :loading="loading" @retry="load(1)" />
    <ResizableTable v-loading="loading" width-key="catalog.process-sets" :data="rows" row-key="id"
      :empty-text="error ? '加载失败' : keyword.trim() ? '无匹配集合' : '暂无工艺集合'">
      <ElTableColumn prop="product_code" label="产品厂编" min-width="150" />
      <ElTableColumn prop="product_name" label="品名" min-width="140" />
      <ElTableColumn label="适用范围" min-width="120">
        <template #default="{ row }">{{ scopeLabel(row) }}</template>
      </ElTableColumn>
      <ElTableColumn prop="set_version" label="集合版本" min-width="110" />
      <ElTableColumn label="加工工艺" min-width="230">
        <template #default="{ row }">{{ processNames(row) }}</template>
      </ElTableColumn>
      <ElTableColumn label="操作" width="90">
        <template #default="{ row }"><ElButton link type="primary" @click="selected = row">详情</ElButton></template>
      </ElTableColumn>
    </ResizableTable>
    <ElPagination v-if="cursors.length > 1" :current-page="page" :page-count="cursors.length" :disabled="loading"
      layout="prev, pager, next" @current-change="load" />
  </DataTableCard>

  <DetailDialog v-if="selected" :title="'工艺集合 · ' + selected.set_version" size="md" @closed="selected = undefined">
    <p>{{ selected.product_code }} · {{ selected.product_name }} · {{ scopeLabel(selected) }}</p>
    <ElTable :data="selected.members" row-key="process_code" max-height="45vh">
      <ElTableColumn prop="process_code" label="工艺编号" min-width="130" />
      <ElTableColumn prop="process_name" label="工艺名称" min-width="150" />
      <ElTableColumn prop="unit_price" label="加工单价" align="right" min-width="120" />
    </ElTable>
  </DetailDialog>

  <StepDialog v-if="canCreate && creating" :title="preview ? '确认创建' : '新建集合'" size="lg"
    :step="preview ? 'preview' : 'edit'" :back-text="preview ? '返回编辑' : undefined"
    :busy="saving" @back="creator?.edit()" @closed="creating = false">
    <ProcessSetCreator ref="creator" :department-code="departmentCode" :scopes="scopes"
      @saving="saving = $event" @created="created" />
    <template #leading>
      <ElButton v-if="!preview" :disabled="saving || !creator?.dirty" @click="creator?.reset()">重置</ElButton>
    </template>
    <template #footer>
      <ElButton type="primary" :loading="saving" @click="preview ? creator?.create() : creator?.review()">
        {{ preview ? '确认创建' : '预览' }}
      </ElButton>
    </template>
  </StepDialog>
</template>
