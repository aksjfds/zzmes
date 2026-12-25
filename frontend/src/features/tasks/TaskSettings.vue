<script setup lang="ts">
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { DialogSummary, DialogSection, DialogTable, StepDialog } from '@/shared/dialog'
import { showActionError } from '@/shared/feedback/actionMessage'
import { operationName } from '@/features/engineering'
import { inspectionLabel, ProcessSetCreator, type ProcessSetOption } from '@/features/workshop'
import { PROCESS_ROUTE } from '@/app/permission/constants'
import { useAuthStore } from '@/app/stores/auth'
import { computed, ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { useCommand } from '@/shared/api/command'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { errorText, readDialog, type ProcessSetOptions, type Task } from '@/features/execution'

const props = defineProps<{ task: Task; schedule: boolean }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const submit = useCommand()
const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const error = ref('')
const params = { task_id: props.task.id }
type Schedule = { revision: number; tasks: Pick<Task, 'id' | 'operation_node_code' | 'item_code' | 'due_date'>[] }
const context = ref<Schedule>()
const processSets = ref<ProcessSetOptions>()
const auth = useAuthStore()
const creating = ref(false)
const creator = ref<InstanceType<typeof ProcessSetCreator>>()
const started = ref(false)
const step = computed(() => creating.value ? 'create' : 'select')
const stepTitle = computed(() => {
  if (props.schedule) return '排产'
  return creating.value ? '新建路线' : '配置工艺'
})
const createdId = ref<number>()
const locked = computed(() => processSets.value?.process_set_locked)
const creationScope = computed(() => {
  const user = auth.user
  if (locked.value || user?.role !== 'production'
    || user.department_code !== props.task.department_code
    || !auth.hasPermission(PROCESS_ROUTE.create)) return null
  return processSets.value?.process_set_scope
})
const selected = ref<number>()
const availableSets = computed(() => {
  const options = processSets.value
  if (!options) return []
  return options.data.filter(item => item.members.length > 0
    && (item.members.at(-1)?.inspection_after === null) === !!options.main_qc_code)
})
const selectedSet = computed(() => availableSets.value.find(item => item.id === selected.value))
const defaultAssembly = computed(() => ['默认组装', '默认组装（自检）'].includes(selectedSet.value?.set_version ?? '')
  && props.task.operation_node_code === 'OP-ASSEMBLY' ? selectedSet.value : undefined)
const date = ref<string | null>(props.task.due_date)

function selectCreated(option: ProcessSetOption) {
  if (!processSets.value) return
  processSets.value.data.push(option)
  selected.value = option.id
  createdId.value = option.id
  creating.value = false
  started.value = false
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    if (props.schedule) {
      context.value = (await readDialog<{ data: Schedule }>('/operation-tasks/schedule-context', params)).data
      if (context.value.revision !== props.task.plan_revision) {
        context.value = undefined
        error.value = '计划已变更，请关闭并重查任务'
      }
    } else {
      processSets.value = await readDialog<ProcessSetOptions>('/operation-tasks/process-sets', params)
      const current = processSets.value.process_set_id
      selected.value = availableSets.value.find(item => item.id === current)?.id
    }
  } catch (cause) {
    loadError.value = errorText(cause)
  } finally {
    loading.value = false
  }
}
async function save() {
  if (saving.value || creating.value || locked.value) return
  saving.value = true
  error.value = ''
  try {
    if (context.value) {
      await submit('put', '/operation-tasks/schedule', {
        expected_revision: context.value.revision, due_date: date.value || null,
      }, params)
    } else if (processSets.value && selectedSet.value) {
      await submit('put', '/operation-tasks/process-sets', {
        expected_revision: processSets.value.plan_revision, process_set_id: selectedSet.value.id,
      }, params)
    } else return
    ElMessage.success(context.value ? '排产日期已保存' : '工艺路线已保存')
    emit('saved')
  } catch (cause) {
    error.value = showActionError(cause, '任务设置保存失败')
  } finally {
    saving.value = false
  }
}
onMounted(load)
</script>
<template>
  <StepDialog :title="stepTitle + ' · ' + task.item_name" :step="step" :busy="saving"
    :back-text="creating ? '上一步' : undefined"
    :cancel-text="locked ? '关闭' : '取消'" @back="creating = false" @closed="emit('close')">
    <LoadErrorAlert :message="loadError" :loading="loading" @retry="load" />
    <DialogSection v-if="context" title="交料日期">
      <ElDatePicker v-model="date" value-format="YYYY-MM-DD" placeholder="交料日期" :disabled="saving" />
      <p>日期同步至以下任务。清空仅取消本任务排产。</p>
      <DialogTable :rows="context.tasks" empty-text="无后续任务">
        <ElTableColumn label="工序"><template #default="{ row }">{{ operationName(row.operation_node_code) }}</template></ElTableColumn>
        <ElTableColumn prop="item_code" label="物料" /><ElTableColumn prop="due_date" label="当前交料日期" />
      </DialogTable>
    </DialogSection>
    <template v-if="processSets">
      <DialogSummary :items="{ 厂编: formatFactoryCode(task), 工序: operationName(task.operation_node_code),
        ...(processSets.process_set_scope ? { 适用范围: processSets.process_set_scope.label } : {}) }" />
      <div v-if="started && creationScope" v-show="creating">
        <ProcessSetCreator ref="creator" :task-product="task.product_code" :initial-assembly="defaultAssembly"
          :next-operations="processSets.next_operations"
          :department-code="task.department_code" :scopes="[creationScope]" :main-qc-code="processSets.main_qc_code"
          @saving="saving = $event" @created="selectCreated" />
      </div>
      <DialogSection v-if="!creating" title="工艺路线">
        <div class="version-row">
          <ElSelect v-model="selected" placeholder="请选择工艺路线" aria-label="工艺路线版本"
            :disabled="saving || locked || !availableSets.length">
            <ElOption v-for="item in availableSets" :key="item.id" :value="item.id"
              :label="'版本 ' + item.set_version + ' · ' + item.members.length + ' 项工艺'" />
          </ElSelect>
          <ElButton v-if="creationScope" type="primary" plain :disabled="saving"
            @click="error = ''; started = true; creating = true">新建路线</ElButton>
        </div>
        <ElAlert v-if="locked" type="info" :closable="false"
          :title="selectedSet ? '已派工，路线和单价已锁定。' : '已派工，路线已锁定且暂无可见版本。'" />
        <ElAlert v-else-if="!availableSets.length" type="info" :closable="false"
          :title="creationScope ? '暂无可用路线，请新建。' : '暂无可用路线，请联系有权限的同事创建。'" />
        <ElAlert v-else-if="selectedSet && selectedSet.id === createdId" type="success" :closable="false"
          title="已选新路线，保存后生效。取消不会删除路线。" />
        <p v-else class="hint">首次派工锁定路线和单价。每道工艺合格后才能派下一道。</p>
        <DialogTable v-if="selectedSet" title="加工工艺" :rows="selectedSet.members" max-height="36vh" row-key="process_code">
          <ElTableColumn type="index" label="步骤" width="65" />
          <ElTableColumn prop="process_name" label="工艺" />
          <ElTableColumn label="工艺后检验">
            <template #default="{ row }">{{ inspectionLabel(row.inspection_after, processSets.main_qc_code) }}</template>
          </ElTableColumn>
          <ElTableColumn prop="unit_price" label="加工单价" align="right" />
        </DialogTable>
      </DialogSection>
    </template>
    <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer>
      <ElButton v-if="creating" type="primary" :loading="saving" @click="creator?.create()">确认创建</ElButton>
      <ElButton v-else-if="!locked" type="primary" :disabled="loading || (!context && !selectedSet)" :loading="saving" @click="save">
        {{ schedule ? '保存' : '保存配置' }}
      </ElButton>
    </template>
  </StepDialog>
</template>

<style scoped>
.version-row { display: flex; align-items: center; flex-wrap: wrap; gap: 10px 20px; margin-bottom: 16px; }
.hint { color: var(--erp-text-secondary); }
.version-row .el-select { flex: 1 1 220px; min-width: 0; }
.el-alert + .el-table { margin-top: 16px; }
</style>
