<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { invalidateQueries } from '@/shared/api/queryReuse'
import { ref, watch } from 'vue'
import { getApiErrorDetail } from '@/shared/api/request'
import { DialogSummary, DialogTable, DetailDialog, ComplexFormDialog, useDialogRequest } from '@/shared/dialog'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import { inspectionLabel, queryProcessSets, type ProcessSetRecord, type SetScope } from '../processSets'
import ProcessSetCreator from './ProcessSetCreator.vue'

const props = defineProps<{ departmentCode: string; scopes: SetScope[]; canView: boolean; canCreate: boolean; refreshVersion?: number }>()
const keyword = ref('')
const rows = ref<ProcessSetRecord[]>([])
const page = ref(1)
const cursors = ref<(number | undefined)[]>([undefined])
const loading = ref(false)
const error = ref('')
const selected = ref<ProcessSetRecord>()
const original = ref<ProcessSetRecord>()
const creating = ref(false)
const saving = ref(false)
const creator = ref<InstanceType<typeof ProcessSetCreator>>()
const startRequest = useDialogRequest()

function scopeLabel(row: ProcessSetRecord) {
  return props.scopes.find(scope => scope.kind === row.scope_kind && scope.code === row.scope_code)?.label
}

function processNames(row: ProcessSetRecord) {
  return row.members.flatMap(member => [member.process_name, inspectionLabel(member.inspection_after)]).join(' → ')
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
    if (!signal.aborted) error.value = getApiErrorDetail(cause)?.message || '路线加载失败'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}

watch(() => props.refreshVersion, () => {
  if (props.canView) void load(page.value)
})
watch(keyword, (_, previous, onCleanup) => {
  if (!props.canView) return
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
  const timer = setTimeout(() => load(1, signal), 300)
  onCleanup(() => clearTimeout(timer))
}, { immediate: true })

function openEditor(row?: ProcessSetRecord) {
  original.value = row
  creating.value = true
}

function created() {
  creating.value = false
  if (!props.canView) return
  if (original.value && !original.value.locked) {
    void load(page.value)
    return
  }
  if (keyword.value) keyword.value = ''
  else void load(1)
}
</script>

<template>
  <DataTableCard :search="canView ? keyword : undefined" @update:search="keyword = $event" search-placeholder="厂编、品名、版本或工艺"
    :search-maxlength="200" :search-loading="loading">
    <template #title>工艺路线</template>
    <template #actions>
      <RefreshButton v-if="canView" :loading="loading" @refresh="invalidateQueries(); load(1)" />
      <ElButton v-if="canCreate" type="primary" @click="openEditor()">新建路线</ElButton>
    </template>
    <LoadErrorAlert :message="error" :loading="loading" @retry="load(1)" />
    <ResizableTable v-if="canView" v-loading="loading" width-key="catalog.process-sets" :data="rows" row-key="id"
      :empty-text="error ? '加载失败' : keyword.trim() ? '无匹配路线' : '暂无工艺路线'">
      <ElTableColumn label="厂编" min-width="165">
        <template #default="{ row }">
          <TableIdentity :primary="row.product_code" :secondary="row.product_name" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="适用范围" min-width="120">
        <template #default="{ row }">{{ scopeLabel(row) }}</template>
      </ElTableColumn>
      <ElTableColumn prop="set_version" label="路线版本" min-width="110" />
      <ElTableColumn label="工艺与检验" min-width="270">
        <template #default="{ row }">{{ processNames(row) }}</template>
      </ElTableColumn>
      <ElTableColumn label="操作" fixed="right" :width="canCreate ? 135 : 90" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <ElButton link type="primary" @click="selected = row">查看</ElButton>
          <ElButton v-if="canCreate" link type="primary" @click="openEditor(row)">编辑</ElButton>
        </template>
      </ElTableColumn>
    </ResizableTable>
    <ElPagination v-if="cursors.length > 1" :current-page="page" :page-count="cursors.length" :disabled="loading"
      layout="prev, pager, next" @current-change="load" />
  </DataTableCard>

  <DetailDialog v-if="selected" :title="'工艺路线 · ' + selected.set_version" size="md" @closed="selected = undefined">
    <DialogSummary :items="{ 厂编: selected.product_code, 产品: selected.product_name, 适用范围: scopeLabel(selected) }" />
    <DialogTable title="加工工艺" :rows="selected.members" row-key="process_code" max-height="45vh">
      <ElTableColumn type="index" label="步骤" width="65" />
      <ElTableColumn prop="process_name" label="工艺名称" min-width="150" />
      <ElTableColumn label="工艺后检验" min-width="125">
        <template #default="{ row }">{{ inspectionLabel(row.inspection_after) }}</template>
      </ElTableColumn>
      <ElTableColumn prop="unit_price" label="加工单价" align="right" min-width="120" />
    </DialogTable>
  </DetailDialog>

  <ComplexFormDialog v-if="canCreate && creating" :title="original ? '编辑路线' : '新建路线'" size="lg"
    :busy="saving" @closed="creating = false">
    <ElAlert v-if="original?.locked" type="info" :closable="false"
      :title="'原版本「' + original.set_version + '」已锁定，请填写新版本名。原任务仍使用原版本。'" />
    <ProcessSetCreator ref="creator" :department-code="departmentCode" :scopes="scopes" :original="original"
      @saving="saving = $event" @created="created" />
    <template #leading>
      <ElButton :disabled="saving || !creator?.dirty" @click="creator?.reset()">重置</ElButton>
    </template>
    <template #footer>
      <ElButton type="primary" :loading="saving" @click="creator?.create()">
        {{ original?.locked ? '另存新版本' : original ? '保存' : '确认创建' }}
      </ElButton>
    </template>
  </ComplexFormDialog>
</template>
