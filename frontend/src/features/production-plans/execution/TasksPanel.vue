<script setup lang="ts">
import PlanActionButton from '../components/PlanActionButton.vue'
import ProductCell from '../components/ProductCell.vue'
import RouteNeighbors from '../components/RouteNeighbors.vue'
import QuantityPair from '@/shared/table/QuantityPair.vue'
import TableIdentity from '@/shared/table/TableIdentity.vue'
import { computed, ref, reactive, watch } from 'vue'
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import { useRoute } from 'vue-router'
import { PROCESS_ROUTE } from '@/permission/constants'
import { useAuthStore } from '@/stores/auth'
import { operationName } from '@/features/process-designer'
import { departmentNames } from '@/features/production-departments'
import { usePage } from '../api/usePage'
import PagedTableCard from '../components/PagedTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import TaskSettings from './TaskSettings.vue'
import StampInputDialog from './StampInputDialog.vue'
import { read, stampRemaining, type Task } from './workshop'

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
const inputTask = ref<{ task: Task; output: boolean }>()
function stampDisabled(task: Task) {
  return task.status !== 'published' || !stampRemaining(task)
}
function overdue(task: Task) {
  return !task.frozen && task.status === 'published' && task.metrics.completed_quantity < task.task_quantity
    && task.due_date && task.due_date < formatBusinessDateTime(new Date().toISOString()).slice(0, 10)
}
const canInput = computed(() => props.departmentCode === 'stamp' && can('stamp:input'))
const canOutput = computed(() => props.departmentCode === 'stamp' && can('stamp:output'))
const canSelectSet = computed(() => !!props.departmentCode && can(PROCESS_ROUTE.configure))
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
  ? canInput.value || canOutput.value || (canSelectSet.value && rows.value.some(task => task.supports_process_set))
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
      <div v-if="advanced" class="filter-row">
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
        <div class="search-actions">
          <ElButton type="primary" :loading="loading" @click="search">查询</ElButton>
          <ElButton @click="reset">重置</ElButton>
        </div>
      </div>
    </template>
    <ResizableTable width-key="execution.tasks" v-loading="loading" :data="rows" row-key="id">
      <ElTableColumn label="计划号" min-width="140">
        <template #default="{ row }">
          <TableIdentity :primary="row.plan_no" :secondary="row.plan_type === 'production' ? '生产' : '备料'" />
        </template>
      </ElTableColumn>
      <ElTableColumn label="厂编" min-width="175">
        <template #default="{row}"><ProductCell :product="row" /></template>
      </ElTableColumn>
      <ElTableColumn label="物料" min-width="155">
        <template #default="{ row }"><TableIdentity :primary="row.item_name" :secondary="row.item_code" /></template>
      </ElTableColumn>
      <ElTableColumn label="工序" min-width="100">
        <template #default="{ row }">{{ operationName(row.operation_node_code) }}</template>
      </ElTableColumn>
      <ElTableColumn label="上游 / 下游" min-width="145">
        <template #default="{ row }"><RouteNeighbors :upstream="row.upstream" :downstream="row.downstream" /></template>
      </ElTableColumn>
      <ElTableColumn v-if="showProcessSet" label="工艺路线" min-width="168" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <template v-if="row.process_set">
            <TableIdentity :primary="row.process_set.set_version" :secondary="row.process_set.process_names.join(' → ')" />
          </template>
          <span v-else-if="row.process_set_id != null" class="erp-muted">已配置（详情受限）</span>
          <ElTag v-else-if="row.supports_process_set" type="warning" size="small">未配置</ElTag>
          <span v-else class="erp-muted">—</span>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="!departmentCode" label="负责部门" min-width="120">
        <template #default="{row}">{{ departmentNames[row.department_code] }}</template>
      </ElTableColumn>
      <ElTableColumn label="完成数 / 计划数" min-width="148" align="right" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <ElTooltip placement="top" effect="light" :disabled="!row.material_flows.length && row.stamp_input_quantity == null && !row.metrics.result_quantity">
            <template #content>
              <div v-if="row.stamp_input_quantity != null">投料 {{ row.stamp_input_quantity }} · 出料 {{ row.stamp_output_quantity }} · 剩余 {{ stampRemaining(row) }}</div>
              <div v-for="flow in row.material_flows" :key="flow.item_code">
                {{ flow.item_code }}　到料 {{ flow.received_quantity }} · 交出 {{ flow.issued_quantity }} · 对方实收 {{ flow.accepted_output_quantity }}
              </div>
              <div v-if="row.metrics.result_quantity">合格 {{ row.metrics.passed_quantity }} · 返修 {{ row.metrics.repair_result_quantity }} · 报废 {{ row.metrics.scrap_quantity }} · 遗失 {{ row.metrics.lost_quantity }}</div>
            </template>
            <span tabindex="0"><QuantityPair :actual="row.metrics.completed_quantity" :total="row.task_quantity" /></span>
          </ElTooltip>
        </template>
      </ElTableColumn>
      <ElTableColumn prop="due_date" label="交料日期" width="120">
        <template #default="{ row }">
          <span>{{ row.due_date || '未安排' }}</span>
          <div v-if="overdue(row)"><ElTag size="small" type="danger">逾期</ElTag></div>
        </template>
      </ElTableColumn>
      <ElTableColumn label="状态" width="88">
        <template #default="{row}">
          <ElTag size="small" :type="row.frozen ? 'warning' : row.status === 'completed' ? 'success' : 'primary'">
            {{ row.frozen ? '已冻结' : row.status === 'completed' ? '已完成' : '已发布' }}
          </ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn v-if="showActions" label="操作" fixed="right" :width="canInput && canOutput ? 210 : canInput || canOutput ? 160 : 100"
        :column-key="departmentCode === 'stamp' ? 'stamp-actions' : undefined" :show-overflow-tooltip="false">
        <template #default="{row}">
          <div :class="{ 'stamp-actions': departmentCode === 'stamp' }">
            <template v-if="row.stamp_input_quantity != null">
              <PlanActionButton v-if="canInput" link :frozen="row.frozen" :disabled="stampDisabled(row)" @click="inputTask = { task: row, output: false }">投料</PlanActionButton>
              <PlanActionButton v-if="canOutput" link :frozen="row.frozen" :disabled="stampDisabled(row)"
                @click="inputTask = { task: row, output: true }">出料</PlanActionButton>
            </template>
            <PlanActionButton :frozen="row.frozen" v-if="row.status === 'published' && (!departmentCode || (canSelectSet && row.supports_process_set))" link @click="selected = row">
              {{ departmentCode ? '配置工艺' : '排产' }}
            </PlanActionButton>
          </div>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </PagedTableCard>
  <StampInputDialog v-if="inputTask" v-bind="inputTask" @close="inputTask = undefined" @saved="saved" />
  <TaskSettings v-if="selected" :task="selected" :schedule="!departmentCode" @close="selected = undefined" @saved="saved" />
</template>
<style scoped>
.stamp-actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px 12px; }
.stamp-actions :deep(.plan-action + .plan-action) { margin-left: 0; }
.stamp-actions :deep(.el-button.is-link) { margin-right: 0; }
</style>
