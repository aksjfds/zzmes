<script setup lang="ts">
import { useCompactViewport } from '@/shared/layout/useCompactViewport'
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { useRefreshCooldown } from '@/shared/layout/useRefreshCooldown'
import { DialogFieldGrid, DialogSection, ComplexFormDialog, useConfirm } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/app/stores/auth'
import { getApiErrorDetail } from '@/shared/api/request'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import {
  createAccount, loadAccounts, setAccountPermissions, setAccountState, updateAccount,
  type AccountScope, type AccountDirectory, type ManagedAccount, type OperationPermission,
} from './api'
import ScopePicker from './ScopePicker.vue'
import { needsScopes, scopeSummary } from './scopes'

const compact = useCompactViewport()
const confirmAction = useConfirm()
const auth = useAuthStore()
const router = useRouter()
const directory = ref<AccountDirectory>({ accounts: [], departments: [] })
const administratorTab = 'administrator'
const activeTab = ref('')
const isAdministratorTab = computed(() => activeTab.value === administratorTab)
const accountQuery = ref('')
const loading = ref(false)
const loadError = ref('')
const saving = ref(false)
const actionError = ref('')
const accountDialog = ref(false)
const permissionDialog = ref(false)
const selected = ref<ManagedAccount>()
const draft = reactive({ username: '', name: '', department: '', password: '' })
const grants = ref<string[]>([])
const scopes = ref<AccountScope[]>([])
const draftDepartment = computed(() => directory.value.departments.find(item => item.code === draft.department))
const useDefault = ref(false)
const departmentNames = computed(() => new Map(directory.value.departments.map(item => [item.code, item.name])))
const selectedDepartment = computed(() => directory.value.departments.find(item => item.code === selected.value?.account_department))
function scopeLabel(account: ManagedAccount) {
  return scopeSummary(directory.value.departments.find(item => item.code === account.account_department), account.scopes)
}
const activeDepartment = computed(() => directory.value.departments.find(item => item.code === activeTab.value))
const departmentAccounts = computed(() => directory.value.accounts.filter(account => account.account_department === activeTab.value))
const accountRows = computed(() => isAdministratorTab.value
  ? directory.value.accounts.filter(account => account.is_system)
  : filterAccounts(accountQuery.value))
const permissionGroups = computed(() => {
  const groups = new Map<string, OperationPermission[]>()
  for (const permission of selectedDepartment.value?.permissions ?? []) {
    const group = groups.get(permission.group) ?? []
    group.push(permission)
    groups.set(permission.group, group)
  }
  return groups
})

function departmentName(account: ManagedAccount) {
  return departmentNames.value.get(account.account_department ?? '') ?? '—'
}

function filterAccounts(query: string) {
  const keyword = query.trim().toLowerCase()
  return departmentAccounts.value.filter(account => [account.username, account.name, departmentName(account), scopeLabel(account)]
    .some(value => value.toLowerCase().includes(keyword)))
}

async function refresh() {
  if (!saving.value) await reloadDirectory()
}

async function reloadDirectory() {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  try {
    directory.value = await loadAccounts()
    if (!isAdministratorTab.value && !departmentNames.value.has(activeTab.value)) {
      activeTab.value = directory.value.departments[0]?.code ?? administratorTab
    }
  }
  catch (error) { loadError.value = getApiErrorDetail(error)?.message || '无法加载账户' }
  finally { loading.value = false }
}

function replaceAccount(account: ManagedAccount) {
  const index = directory.value.accounts.findIndex(item => item.id === account.id)
  if (index < 0) directory.value.accounts.push(account)
  else directory.value.accounts.splice(index, 1, account)
}

function editAccount(account?: ManagedAccount) {
  selected.value = account
  actionError.value = ''
  scopes.value = []
  Object.assign(draft, {
    username: account?.username ?? '',
    name: account?.name ?? '',
    department: account ? '' : activeTab.value,
    password: '',
  })
  accountDialog.value = true
}

async function saveAccount() {
  const account = selected.value
  const name = draft.name.trim()
  const username = draft.username.trim()
  const password = draft.password.trim()
  const minimum = account?.is_system ? 12 : 8
  if (!name) {
    actionError.value = warnInput('请填写姓名')
    return
  }
  if (!account && (!draft.department || !/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(username))) {
    actionError.value = warnInput(!draft.department ? '请选择部门' : !username ? '请填写用户名'
      : '用户名须以字母或数字开头，只能包含字母、数字、点、下划线和短横线')
    return
  }
  if (!account && needsScopes(draftDepartment.value) && !scopes.value.length) {
    actionError.value = warnInput('请选择数据范围')
    return
  }
  if ((!account || password) && password.length < minimum) {
    actionError.value = warnInput(`密码至少需要 ${minimum} 个字符`)
    return
  }
  await save(async () => {
    const result = account
      ? await updateAccount(account.id, { name, password: password || null, revision: account.revision })
      : await createAccount({
          username, name, department: draft.department, password,
          scopes: scopes.value,
        })
    replaceAccount(result)
    accountDialog.value = false
    draft.password = ''
    ElMessage.success(account ? '账户已更新' : '账户已创建')
    if (account?.is_system && password) {
      auth.clearSession()
      await router.replace({ path: '/login', query: { entry: 'administrator' } })
    } else if (account?.is_system && auth.user) {
      auth.user.name = result.name
    }
  })
}

async function save(action: () => Promise<void>) {
  if (saving.value) return
  saving.value = true
  actionError.value = ''
  try { await action() }
  catch (error) {
    actionError.value = showActionError(error, '保存失败，请刷新核对账户信息')
  } finally { saving.value = false }
}

async function changeState(account: ManagedAccount) {
  if (saving.value) return
  if (account.enabled) {
    await confirmAction({
      title: '停用账户', type: 'danger', confirmText: '确认停用',
      message: `停用 ${account.name}（${account.username}）后，当前登录会话将失效。`,
      submit: async () => { replaceAccount(await setAccountState(account, false)) },
      successMessage: '账户已停用',
    })
    return
  }
  await save(async () => {
    replaceAccount(await setAccountState(account, true))
    ElMessage.success('账户已启用')
  })
}

function editPermissions(account: ManagedAccount) {
  selected.value = account
  grants.value = [...account.permissions]
  scopes.value = [...account.scopes]
  useDefault.value = account.uses_default_permissions
  actionError.value = ''
  permissionDialog.value = true
}

function restoreDefaults() {
  if (!selectedDepartment.value) return
  grants.value = [...selectedDepartment.value.default_permissions]
  useDefault.value = true
}

async function savePermissions() {
  const account = selected.value
  if (!account) return
  if (needsScopes(selectedDepartment.value) && !scopes.value.length) {
    actionError.value = warnInput('请选择数据范围')
    return
  }
  await save(async () => {
    replaceAccount(await setAccountPermissions(account, useDefault.value ? null : grants.value, scopes.value))
    permissionDialog.value = false
    ElMessage.success('权限已保存')
  })
}

onMounted(refresh)

const refreshCooldown = useRefreshCooldown()
</script>

<template>
  <div class="page-container account-admin">
    <header class="page-heading"><h1>账户管理</h1></header>
    <ElTabs v-if="activeTab" v-model="activeTab" class="workspace-tabs" aria-label="账户分组">
      <ElTabPane label="管理员" :name="administratorTab" />
      <ElTabPane v-for="item in directory.departments" :key="item.code" :label="item.name" :name="item.code" />
    </ElTabs>
    <DataTableCard :search="isAdministratorTab ? undefined : accountQuery" search-placeholder="用户名、姓名、部门或数据范围"
      @update:search="accountQuery = $event">
      <template #title>{{ isAdministratorTab ? '管理员账户' : '账户管理' }}</template>
      <template #actions>
        <RefreshButton :loading="loading" :disabled="saving" :cooldown="refreshCooldown" @refresh="refresh" />
        <ElButton v-if="!isAdministratorTab" type="primary" :disabled="loading || saving || !activeTab" @click="editAccount()">创建账户</ElButton>
      </template>
      <LoadErrorAlert :message="loadError" :loading="loading" @retry="refresh" />
      <ResizableTable v-loading="loading" width-key="admin-accounts" :data="accountRows" row-key="id" stripe>
        <ElTableColumn class-name="data-reference" prop="username" label="用户名" min-width="155" />
        <ElTableColumn class-name="data-primary" prop="name" label="姓名" min-width="140" />
        <ElTableColumn v-if="!isAdministratorTab" label="部门" width="100"><template #default="{ row }">{{ departmentName(row) }}</template></ElTableColumn>
        <ElTableColumn v-if="needsScopes(activeDepartment)" label="数据范围" min-width="165">
          <template #default="{ row }">{{ scopeLabel(row) }}</template>
        </ElTableColumn>
        <ElTableColumn label="状态" width="110">
          <template #default="{ row }">
            <ElTag size="small" :type="!row.enabled ? 'info' : row.has_password ? 'success' : 'warning'" effect="light">
              {{ !row.enabled ? '停用' : row.has_password ? '启用' : '待设置密码' }}
            </ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn label="操作" :width="isAdministratorTab ? 100 : 210" :fixed="compact ? false : 'right'" class-name="table-actions" :show-overflow-tooltip="false">
          <template #default="{ row }">
            <ElButton link type="primary" :disabled="saving" @click="editAccount(row)">编辑</ElButton>
            <ElButton v-if="!row.is_system" link type="primary" :disabled="saving || loading" @click="editPermissions(row)">分配权限</ElButton>
            <ElButton v-if="!row.is_system" link :type="row.enabled ? 'warning' : 'success'" :disabled="saving" @click="changeState(row)">{{ row.enabled ? '停用' : '启用' }}</ElButton>
          </template>
        </ElTableColumn>
      </ResizableTable>
    </DataTableCard>
  </div>
  <ComplexFormDialog v-model="accountDialog" :title="selected ? '编辑账户' : '创建账户'" @closed="draft.password = ''" size="complex" :busy="saving">
    <DialogSection title="账户资料">
      <ElForm label-position="top" @input="actionError = ''" @change="actionError = ''" @submit.prevent="saveAccount">
        <DialogFieldGrid>
          <ElFormItem label="用户名"><ElInput v-model="draft.username" :disabled="Boolean(selected)" maxlength="50" autocomplete="off" /></ElFormItem>
          <ElFormItem label="姓名"><ElInput v-model="draft.name" maxlength="100" /></ElFormItem>
          <ElFormItem v-if="!selected" label="部门">
            <ElSelect v-model="draft.department" @change="scopes = []" placeholder="选择部门">
              <ElOption v-for="item in directory.departments" :key="item.code" :label="item.name" :value="item.code" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem v-if="!selected && draftDepartment && needsScopes(draftDepartment)" label="数据范围">
            <ScopePicker v-model="scopes" :department="draftDepartment" @update:model-value="actionError = ''" />
          </ElFormItem>
          <ElFormItem :label="selected ? '新密码' : '登录密码'">
            <ElInput v-model="draft.password" type="password" show-password autocomplete="new-password" maxlength="100" :placeholder="selected ? '留空不修改' : '至少 8 个字符'" />
          </ElFormItem>
        </DialogFieldGrid>
        <p v-if="actionError" class="form-error" role="alert">{{ actionError }}</p>
      </ElForm>
    </DialogSection>
    <template #footer>
      <ElButton type="primary" :loading="saving" @click="saveAccount">保存账户</ElButton>
    </template>
  </ComplexFormDialog>
  <ComplexFormDialog v-model="permissionDialog" title="分配权限" size="complex" :busy="saving">
    <DialogSection title="权限范围">
      <div v-if="selected" class="permission-heading">
        <strong>{{ selected.name }} · {{ departmentName(selected) }}</strong>
        <ElTag :type="useDefault ? 'info' : 'primary'">{{ useDefault ? '部门默认' : '自定义' }} · 已选 {{ grants.length }} / {{ selectedDepartment?.permissions.length }} 项</ElTag>
      </div>
      <fieldset v-if="selectedDepartment && needsScopes(selectedDepartment)" class="scope-permissions">
        <legend>数据范围</legend>
        <ScopePicker v-model="scopes" :department="selectedDepartment" :disabled="saving" @update:model-value="actionError = ''" />
      </fieldset>
      <ElCheckboxGroup aria-label="按类别分配权限" v-model="grants" class="permission-groups" :disabled="saving" @change="useDefault = false">
        <fieldset v-for="[group, options] in permissionGroups" :key="group">
          <legend>{{ group }}</legend>
          <div class="permission-options">
            <ElCheckbox v-for="item in options" :key="item.code" :value="item.code">{{ item.label }}</ElCheckbox>
          </div>
        </fieldset>
      </ElCheckboxGroup>
      <p v-if="actionError" class="form-error" role="alert">{{ actionError }}</p>
    </DialogSection>
    <template #leading><ElButton class="restore-permissions" :disabled="saving" @click="restoreDefaults">恢复默认</ElButton></template>
    <template #footer><ElButton type="primary" :loading="saving" @click="savePermissions">保存权限</ElButton></template>
  </ComplexFormDialog>
</template>

<style scoped>
.account-admin { padding: clamp(16px, 3vw, 32px); display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.page-heading h1 { margin: 0; font-size: 24px; }
.account-admin :deep(.workspace-tabs > .el-tabs__header) { margin-bottom: 0; }
.permission-options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px 16px; }
.permission-heading { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; justify-content: space-between; }
.permission-options :deep(.el-checkbox__label) { white-space: normal; line-height: 1.4; }
.restore-permissions { margin-right: auto; }
.permission-groups { display: grid; gap: 12px; margin-top: 16px; max-height: min(52vh, 500px); overflow: auto; padding: 4px; }
.permission-groups fieldset { border: 1px solid var(--erp-border); border-radius: 8px; padding: 4px 14px 10px; min-width: 0; }
.permission-groups legend { padding-inline: 5px; font-size: 14px; font-weight: 600; line-height: 1.5; }
.scope-permissions { border: 1px solid var(--erp-border); border-radius: 8px; margin: 14px 0 0; padding: 4px 14px 10px; min-width: 0; }
.scope-permissions legend { padding-inline: 5px; font-size: 14px; font-weight: 600; }
.permission-options :deep(.el-checkbox) { height: auto; min-height: 30px; white-space: normal; margin: 0; }
.form-error { color: var(--el-color-danger); }
@media (max-width: 540px) { .permission-options { grid-template-columns: 1fr; } }
</style>
