<script setup lang="ts">
import { computed, ref, reactive, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { operationName } from '@/features/process-designer'
import { departmentNames } from '@/features/production-departments'
import { usePage } from '../api/usePage'
import PagedTableCard from '../components/PagedTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import TaskSettings from './TaskSettings.vue'
import StampInputDialog from './StampInputDialog.vue'
import { read, type Task } from './workshop'

const props = defineProps<{ departmentCode: string }>()
const route = useRoute()
const { hasPermission: can } = useAuthStore()
const defaults = {
  plan_no: '', kind: '', keyword: '', due_from: '', due_to: '',
  status: '', department_code: '', order_no: '',
}
const draft = reactive({ ...defaults })
const advanced = ref(false)
function reset() {
  Object.assign(draft, defaults)
  search()
}
function applyPlanLink() {
  draft.plan_no = typeof route.query.plan_no === 'string' ? route.query.plan_no : ''
  advanced.value = Boolean(draft.plan_no)
  draft.kind = route.query.kind === 'production' || route.query.kind === 'stocking' ? route.query.kind : ''
}
applyPlanLink()
const filters = ref({ ...draft })
const selected = ref<Task>()
const inputTask = ref<Task>()
const canInput = computed(() => props.departmentCode === 'stamp' && can('stamp:input'))
const canSelectSet = computed(() => !!props.departmentCode && can('grinding:assign'))
const page = usePage<Task>(async (after_id, page_number) => {
  const url = props.departmentCode ? '/departments/' + encodeURIComponent(props.departmentCode) + '/work-orders' : '/operation-tasks'
  const { status, ...values } = filters.value
  const params = Object.fromEntries(Object.entries(values).filter(([, value]) => value))
  return read<{ data: Task[]; total: number | null; next_after_id: number | null }>(url, {
    ...params, [props.departmentCode ? 'status' : 'state']: status || undefined, after_id, page_number,
  })
}, [filters])
const { rows, loading, error, refresh: load } = page
const showProcessSet = computed(() => rows.value.some(task => task.supports_process_set || task.process_set_id != null))
const showActions = computed(() => props.departmentCode
  ? canInput.value || (canSelectSet.value && rows.value.some(task => task.supports_process_set))
  : can('plan:schedule'))

function search() {
  if (draft.plan_no && !draft.kind) { error.value = '按计划号查询须选生产或备料'; return }
  if (draft.due_from && draft.due_to && draft.due_from > draft.due_to) {
    error.value = '交料开始日不能晚于截止日'
    return
  }
  if (draft.kind === 'stocking') draft.order_no = ''
  if (props.departmentCode) draft.department_code = ''
  filters.value = { ...draft }
}
watch(() => [props.departmentCode, route.query.plan_no, route.query.kind], () => {
  applyPlanLink()
  selected.value = undefined
  inputTask.value = undefined
  search()
})

watch([() => draft.keyword, () => draft.department_code], search)

function saved() {
  selected.value = undefined
  inputTask.value = undefined
  void load()
}
</script>
<template>
  <PagedTableCard :page="page" :title="departmentCode ? '工序任务' : '任务与排产'" v-model:search="draft.keyword" search-placeholder="计划号 / 产品 / 配件">
    <template #filters>
      <ElFormItem v-if="!departmentCode">
        <ElSelect v-model="draft.department_code" placeholder="生产部门" clearable>
          <ElOption v-for="(name, code) in departmentNames" :key="code" :value="code" :label="name" />
        </ElSelect>
      </ElFormItem>
      <ElButton link type="primary" :aria-expanded="advanced" @click="advanced = !advanced">{{ advanced ? '收起筛选' : '更多筛选' }}</ElButton>
      <div v-if="advanced" class="task-filters">
        <ElFormItem><ElSelect v-model="draft.kind" placeholder="计划类型" clearable>
          <ElOption value="production" label="生产" /><ElOption value="stocking" label="备料" />
        </ElSelect></ElFormItem>
        <ElFormItem><ElInput v-model.trim="draft.plan_no" placeholder="完整计划号" maxlength="200" clearable /></ElFormItem>
        <ElFormItem v-if="draft.kind !== 'stocking'"><ElInput v-model.trim="draft.order_no" placeholder="客户单号" maxlength="200" clearable /></ElFormItem>
        <ElFormItem><ElSelect v-model="draft.status" placeholder="计划状态" clearable>
          <ElOption value="published" label="已发布" /><ElOption value="completed" label="已完成" />
        </ElSelect></ElFormItem>
        <ElFormItem><ElDatePicker v-model="draft.due_from" placeholder="交料开始日" value-format="YYYY-MM-DD" /></ElFormItem>
        <ElFormItem><ElDatePicker v-model="draft.due_to" placeholder="交料截止日" value-format="YYYY-MM-DD" /></ElFormItem>
        <ElButton type="primary" :loading="loading" @click="search">查询</ElButton>
        <ElButton @click="reset">重置</ElButton>
      </div>
    </template>
    <ResizableTable width-key="execution.tasks" v-loading="loading" :data="rows" row-key="id">
      <ElTableColumn label="计划" min-width="160"><template #default="{row}">{{ row.plan_type === 'production' ? '生产' : '备料' }} · {{ row.plan_no }}</template></ElTableColumn>
      <ElTableColumn label="产品 / 版本 / 版号" min-width="192">
        <template #default="{row}">{{ row.product_name }} · {{ row.product_code }} / {{ row.version }} / {{ row.edition }}</template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155"><template #default="{row}">{{ row.item_code }} · {{ row.item_name }}</template></ElTableColumn>
      <ElTableColumn label="工序" min-width="100">
        <template #default="{ row }">{{ operationName(row.operation_node_code) }}</template>
      </ElTableColumn>
      <ElTableColumn v-if="showProcessSet" label="工艺集合" min-width="210">
        <template #default="{ row }">
          <template v-if="row.process_set">
            <strong class="set-version">{{ row.process_set.set_version }}</strong>
            <span>{{ row.process_set.process_names.join('、') }}</span>
          </template>
          <span v-else-if="row.process_set_id != null" class="erp-muted">已配置（详情受限）</span>
          <ElTag v-else-if="row.supports_process_set" type="warning" size="small">未配置</ElTag>
          <span v-else class="erp-muted">—</span>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="!departmentCode" label="负责部门" min-width="120">
        <template #default="{row}">{{ departmentNames[row.department_code] }}</template>
      </ElTableColumn>
      <ElTableColumn label="完成数 / 计划数" min-width="130">
        <template #default="{ row }">{{ row.metrics.completed_quantity }} / {{ row.task_quantity }}</template>
      </ElTableColumn>
      <ElTableColumn prop="due_date" label="交料日期" width="125" />
      <ElTableColumn label="状态" width="95"><template #default="{row}">{{ row.frozen ? '已冻结' : row.status === 'completed' ? '已完成' : '已发布' }}</template></ElTableColumn>
      <ElTableColumn v-if="showActions" label="操作" :min-width="canInput ? 152 : 100" :show-overflow-tooltip="false">
        <template #default="{row}">
          <ElButton v-if="canInput && row.stamp_input_quantity != null" link type="primary"
            :disabled="row.frozen || row.status !== 'published' || row.stamp_input_quantity >= row.task_quantity"
            @click="inputTask = row">{{ row.stamp_input_quantity >= row.task_quantity ? '已投满' : '投料' }}</ElButton>
          <ElButton v-if="!row.frozen && row.status === 'published' && (!departmentCode || (canSelectSet && row.supports_process_set))" link type="primary" @click="selected = row">
            {{ departmentCode ? '配置工艺' : '排产' }}
          </ElButton>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <StampInputDialog v-if="inputTask" :task="inputTask" @close="inputTask = undefined" @saved="saved" />
  <TaskSettings v-if="selected" :task="selected" :schedule="!departmentCode" @close="selected = undefined" @saved="saved" />
</template>
<style scoped>
.set-version { margin-right: 8px; color: var(--erp-primary); font-weight: 600; }
.task-filters { display: flex; flex: 1 0 100%; flex-wrap: wrap; gap: 16px; }
</style>
