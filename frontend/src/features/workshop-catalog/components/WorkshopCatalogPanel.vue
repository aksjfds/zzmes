<script setup lang="ts">
import { FormDialog } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { computed, onMounted, onBeforeUnmount, ref, toRef, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { queryProductionWorkshops, type ProductionWorkshop } from '@/features/production-departments'
import { useAuthStore } from '@/stores/auth'
import { getApiErrorDetail } from '@/api/request'
import { queryWorkshopRecords, saveWorkshopRecord, type CatalogKind, type WorkshopRecord } from '../api'
const auth = useAuthStore()
const props = defineProps<{ kind: CatalogKind }>()
const kind = toRef(props, 'kind')
const direct = computed(() => auth.user?.department_code === 'outsource')
const label = computed(() => kind.value === 'workers' ? (direct.value ? '加工商' : '工人') : '工艺')
const canManage = computed(() => auth.hasPermission(`grinding:${kind.value}:manage`))
const rows = ref<WorkshopRecord[]>([]), keyword = ref(''), page = ref(1), total = ref(0)
const loading = ref(false), saving = ref(false), error = ref(''), saveError = ref(''), editing = ref(false)
const workshops = ref<ProductionWorkshop[]>([]), workshop = ref<string>()
const code = ref('')
const payType = ref<'piece' | 'time'>('piece')
const recordId = ref<string>(), name = ref(''), enabled = ref(true)
let active = true, sequence = 0
async function load() {
  const current = ++sequence
  loading.value = true
  error.value = ''
  rows.value = []
  try {
    const [result, choices] = await Promise.all([
      queryWorkshopRecords(kind.value, page.value, keyword.value.trim()),
      canManage.value && !direct.value ? queryProductionWorkshops() : [],
    ])
    if (!active || current !== sequence) return
    const lastPage = Math.max(1, Math.ceil(result.total / 20))
    if (page.value > lastPage) {
      page.value = lastPage
      await load()
      return
    }
    workshops.value = choices
    rows.value = result.data
    total.value = result.total
  } catch (cause) { if (active && current === sequence) error.value = getApiErrorDetail(cause)?.message || '档案加载失败' }
  finally { if (active && current === sequence) loading.value = false }
}
watch(keyword, (_, __, onCleanup) => {
  const timer = setTimeout(search, 250)
  onCleanup(() => clearTimeout(timer))
})
function search() { page.value = 1; void load() }
function open(row?: WorkshopRecord) { recordId.value = row?.code; code.value = row?.code ?? ''; payType.value = row?.pay_type ?? 'piece'; workshop.value = row?.workshop_code ?? (workshops.value.length === 1 ? workshops.value[0]?.code : undefined); name.value = row?.name || ''; enabled.value = row?.enabled ?? true; saveError.value = ''; editing.value = true }
async function save() {
  if (saving.value || !canManage.value) return
  if (!code.value.trim() || (!direct.value && !workshop.value) || !name.value.trim()) { saveError.value = warnInput(direct.value ? '请填写编号和名称' : '请选择车间，填写编号和名称'); return }
  saving.value = true; saveError.value = ''
  try { await saveWorkshopRecord(kind.value, {
    code: code.value.trim(), workshop_code: direct.value ? null : workshop.value ?? null, name: name.value.trim(), enabled: enabled.value,
    pay_type: kind.value === 'workers' ? payType.value : undefined,
  }, !!recordId.value); if (active) { editing.value = false; ElMessage.success('档案已保存'); await load() } }
  catch (cause) { if (active) saveError.value = showActionError(cause, '档案保存失败') }
  finally { if (active) saving.value = false }
}
onMounted(load)
onBeforeUnmount(() => { active = false; sequence += 1 })

</script>
<template>
  <DataTableCard class="catalog-panel" v-model:search="keyword" :search-maxlength="100" :search-placeholder="label" :search-loading="loading">
    <template #title>{{ label }}</template>
    <template #actions>
      <ElButton :loading="loading" @click="load">刷新</ElButton>
      <ElButton v-if="canManage" @click="open()">新增{{ label }}</ElButton>
    </template>

    <ElAlert v-if="error" :title="error" type="error" :closable="false" /><ElButton v-if="error" @click="load">重新加载</ElButton>
    <ResizableTable :width-key="`grinding.catalog.${kind}`" v-loading="loading" :data="rows" row-key="code" empty-text="暂无档案">
      <ElTableColumn prop="code" label="编号" min-width="120" />
      <ElTableColumn v-if="kind === 'workers'" :label="direct ? '计价方式' : '工种'" width="90">
        <template #default="{ row }">{{ row.pay_type === 'piece' ? '计件' : '计时' }}</template>
      </ElTableColumn>
      <ElTableColumn prop="name" :label="kind === 'workers' ? (direct ? '加工商名称' : '工人姓名') : '工艺名称'" min-width="200" />
      <ElTableColumn v-if="!direct" prop="workshop_name" label="车间／检验点" min-width="120" />
      <ElTableColumn label="状态" width="110"><template #default="{ row }"><ElTag :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</ElTag></template></ElTableColumn>
      <ElTableColumn v-if="canManage" label="操作" width="110"><template #default="{ row }"><ElButton link type="primary" @click="open(row)">编辑</ElButton></template></ElTableColumn>
    </ResizableTable>
    <p v-if="total > 2000">共 {{ total }} 条，仅显示前 100 页，请缩小范围。</p>
    <ElPagination v-model:current-page="page" :page-size="20" :total="Math.min(total, 2000)" @current-change="load" layout="prev, pager, next, total" />
    <FormDialog v-if="canManage" v-model="editing" :title="`${recordId ? '编辑' : '新增'}${label}`" size="sm" :busy="saving">
      <ElAlert v-if="saveError" :title="saveError" type="error" :closable="false" />
      <ElForm label-position="top" :disabled="saving" @submit.prevent="save">
        <ElFormItem label="编号" required><ElInput v-model="code" :disabled="!!recordId" maxlength="100" /></ElFormItem>
        <ElFormItem v-if="kind === 'workers'" :label="direct ? '计价方式' : '工种'" required>
          <ElRadioGroup v-model="payType"><ElRadio value="piece">计件</ElRadio><ElRadio v-if="auth.user?.department_code !== 'qc'" value="time">计时</ElRadio></ElRadioGroup>
        </ElFormItem>
        <ElFormItem v-if="!direct" label="车间" required><ElSelect v-model="workshop" :disabled="!!recordId" placeholder="选择车间"><ElOption v-for="item in workshops" :key="item.code" :value="item.code" :label="item.name" /></ElSelect></ElFormItem><ElFormItem label="名称" required><ElInput v-model="name" maxlength="100" show-word-limit /></ElFormItem><ElFormItem label="状态"><ElSwitch v-model="enabled" active-text="启用" inactive-text="停用" /></ElFormItem></ElForm>
      <template #footer><ElButton type="primary" :loading="saving" @click="save">保存{{ label }}</ElButton></template>
    </FormDialog>

</DataTableCard>
</template>
<style scoped>

.el-pagination { margin-top: 24px; max-width: 100%; overflow-x: auto; }

</style>
