<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { invalidateQueries } from '@/shared/api/queryReuse'
import { DialogFieldGrid, DialogSection, ComplexFormDialog } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { computed, onMounted, onBeforeUnmount, ref, toRef, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { queryProductionWorkshops, type ProductionWorkshop } from '@/features/organization'
import { useAuthStore } from '@/app/stores/auth'
import { getApiErrorDetail } from '@/shared/api/request'
import { queryWorkshopRecords, saveWorkshopRecord, type CatalogKind, type WorkshopRecord } from '../api'
const auth = useAuthStore()
const emit = defineEmits<{ changed: [] }>()
const props = defineProps<{ kind: CatalogKind }>()
const kind = toRef(props, 'kind')
const direct = computed(() => auth.user?.department_code === 'outsource')
const label = computed(() => kind.value === 'workers' ? (direct.value ? '加工商' : '工人') : '工艺')
const canView = computed(() => auth.hasPermission(`grinding:${kind.value}:view`))
const canAdd = computed(() => auth.hasPermission(`grinding:${kind.value}:add`))
const canEdit = computed(() => auth.hasPermission(`grinding:${kind.value}:manage`))
const canManage = computed(() => canAdd.value || canEdit.value)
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
      canView.value ? queryWorkshopRecords(kind.value, page.value, keyword.value.trim()) : { data: [], total: 0 },
      canManage.value && !direct.value ? queryProductionWorkshops() : [],
    ])
    if (!active || current !== sequence) return
    const lastPage = Math.max(1, Math.ceil(result.total / 20))
    if (page.value > lastPage) {
      page.value = lastPage
      await load()
      return
    }
    const allowed = auth.user?.workshop_codes
    workshops.value = allowed == null ? choices : choices.filter(shop => allowed.includes(shop.code))
    rows.value = result.data
    total.value = result.total
  } catch (cause) { if (active && current === sequence) error.value = getApiErrorDetail(cause)?.message || '档案加载失败' }
  finally { if (active && current === sequence) loading.value = false }
}
watch(keyword, (_, __, onCleanup) => {
  const timer = setTimeout(search, 300)
  onCleanup(() => clearTimeout(timer))
})
function search() { page.value = 1; void load() }
function open(row?: WorkshopRecord) { recordId.value = row?.code; code.value = row?.code ?? ''; payType.value = row?.pay_type ?? 'piece'; workshop.value = row?.workshop_code ?? (workshops.value.length === 1 ? workshops.value[0]?.code : undefined); name.value = row?.name || ''; enabled.value = row?.enabled ?? true; saveError.value = ''; editing.value = true }
async function save() {
  if (saving.value || !(recordId.value ? canEdit.value : canAdd.value)) return
  const issue = !direct.value && !workshop.value ? '请选择车间'
    : !code.value.trim() ? '请填写编号' : !name.value.trim() ? '请填写名称' : ''
  if (issue) {
    saveError.value = warnInput(issue)
    return
  }
  saving.value = true; saveError.value = ''
  try { await saveWorkshopRecord(kind.value, {
    code: code.value.trim(), workshop_code: direct.value ? null : workshop.value ?? null, name: name.value.trim(), enabled: enabled.value,
    pay_type: kind.value === 'workers' ? payType.value : undefined,
  }, !!recordId.value); if (active) { editing.value = false; emit('changed'); ElMessage.success('档案已保存'); await load() } }
  catch (cause) { if (active) saveError.value = showActionError(cause, '档案保存失败') }
  finally { if (active) saving.value = false }
}
onMounted(load)
onBeforeUnmount(() => { active = false; sequence += 1 })

</script>
<template>
  <DataTableCard class="catalog-panel" :search="canView ? keyword : undefined" @update:search="keyword = $event" :search-maxlength="100" :search-placeholder="label" :search-loading="loading">
    <template #title>{{ label }}</template>
    <template #actions>
      <RefreshButton v-if="canView" :loading="loading" @refresh="invalidateQueries(); load()" />
      <ElButton v-if="canAdd" @click="open()">新增{{ label }}</ElButton>
    </template>

    <ElAlert v-if="error" :title="error" type="error" :closable="false" /><ElButton v-if="error" @click="load">重新加载</ElButton>
    <ResizableTable v-if="canView" :width-key="`grinding.catalog.${kind}`" v-loading="loading" :data="rows" row-key="code" empty-text="暂无档案">
      <ElTableColumn class-name="data-reference" prop="code" label="编号" min-width="120" />
      <ElTableColumn v-if="kind === 'workers'" :label="direct ? '计价方式' : '工种'" width="90">
        <template #default="{ row }">{{ row.pay_type === 'piece' ? '计件' : '计时' }}</template>
      </ElTableColumn>
      <ElTableColumn class-name="data-primary" prop="name" :label="kind === 'workers' ? (direct ? '加工商名称' : '工人姓名') : '工艺名称'" min-width="200" />
      <ElTableColumn v-if="!direct" prop="workshop_name" :label="kind === 'processes' ? '归属' : '车间／检验点'" min-width="120" />
      <ElTableColumn label="状态" width="110"><template #default="{ row }"><ElTag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</ElTag></template></ElTableColumn>
      <ElTableColumn v-if="canEdit" label="操作" fixed="right" width="110" class-name="table-actions" :show-overflow-tooltip="false"><template #default="{ row }"><ElButton v-if="!row.group_code" link type="primary" @click="open(row)">编辑</ElButton></template></ElTableColumn>
    </ResizableTable>
    <p v-if="total > 2000">共 {{ total }} 条，仅显示前 100 页，请缩小范围。</p>
    <ElPagination v-if="canView" v-model:current-page="page" :page-size="20" :total="Math.min(total, 2000)" @current-change="load" layout="prev, pager, next, total" />
    <ComplexFormDialog v-if="canManage" v-model="editing" :title="`${recordId ? '编辑' : '新增'}${label}`" size="complex" :busy="saving">
      <DialogSection title="基本资料">
        <ElAlert v-if="saveError" :title="saveError" type="error" :closable="false" />
        <ElForm label-position="top" :disabled="saving" @input="saveError = ''" @change="saveError = ''" @submit.prevent="save">
          <DialogFieldGrid>
            <ElFormItem label="编号" required><ElInput v-model="code" :disabled="!!recordId" maxlength="100" /></ElFormItem>
            <ElFormItem v-if="kind === 'workers'" :label="direct ? '计价方式' : '工种'" required>
              <ElRadioGroup v-model="payType"><ElRadio value="piece">计件</ElRadio><ElRadio v-if="auth.user?.department_code !== 'qc'" value="time">计时</ElRadio></ElRadioGroup>
            </ElFormItem>
            <ElFormItem v-if="!direct" label="车间" required><ElSelect v-model="workshop" :disabled="!!recordId" placeholder="选择车间"><ElOption v-for="item in workshops" :key="item.code" :value="item.code" :label="item.name" /></ElSelect></ElFormItem>
            <ElFormItem label="名称" required><ElInput v-model="name" maxlength="100" show-word-limit /></ElFormItem>
            <ElFormItem label="状态"><ElSwitch v-model="enabled" active-text="启用" inactive-text="停用" /></ElFormItem>
          </DialogFieldGrid>
        </ElForm>
      </DialogSection>
      <template #footer><ElButton type="primary" :loading="saving" @click="save">保存{{ label }}</ElButton></template>
    </ComplexFormDialog>

</DataTableCard>
</template>
<style scoped>

.el-pagination { margin-top: 24px; max-width: 100%; overflow-x: auto; }

</style>
