<script setup lang="ts">
import { showActionError } from '@/shared/feedback/actionMessage'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { queryDepartmentLoginOptions } from '@/api/auth'
import { getApiErrorDetail } from '@/api/request'
import { useAuthStore } from '@/stores/auth'
import { ADMIN_ACCOUNTS } from '@/permission/constants'
import { getDefaultDashboardPath } from '@/permission/defaultRoute'
import AppIcon from '@/shared/icons/AppIcon.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { erpMotion } from '@/shared/motion/tokens'
import { useMotion } from '@/shared/motion/useMotion'
import type { LoginDepartmentOption } from '@/types/auth'

const authStore = useAuthStore()
const route = useRoute()
const router = useRouter()
const loginPanel = ref<HTMLElement | null>(null)
const { play, finishAll } = useMotion()
const administrator = computed(() => route.query.entry === 'administrator')
const departments = ref<LoginDepartmentOption[]>([])
const department = ref('')
const account = ref('')
const accounts = computed(() => departments.value.find(item => item.code === department.value)?.accounts ?? [])
const username = computed(() => administrator.value ? 'admin' : accounts.value.find(item => item.username === account.value)?.username ?? '')
const password = ref('')
const seedPassword = import.meta.env.DEV && !import.meta.env.VITE_API_BASE_URL?.trim()
  ? import.meta.env.VITE_DEV_SEED_PASSWORD?.trim()
  : undefined
const manualLogin = ref(!seedPassword)
const loginPassword = computed(() => manualLogin.value ? password.value : seedPassword)
const loginError = ref('')
const optionsError = ref('')
const optionsLoading = ref(false)

async function loadOptions() {
  if (optionsLoading.value) return
  optionsLoading.value = true
  optionsError.value = ''
  try {
    departments.value = await queryDepartmentLoginOptions()
  } catch (error) {
    optionsError.value = getApiErrorDetail(error)?.message || '无法加载部门账户'
  } finally {
    optionsLoading.value = false
  }
}

watch(administrator, admin => {
  manualLogin.value = !seedPassword
  department.value = ''
  account.value = ''
  password.value = ''
  loginError.value = ''
  if (!admin) void loadOptions()
}, { immediate: true })

watch(department, () => { account.value = '' })
watch(account, () => {
  manualLogin.value = !seedPassword
  password.value = ''
  loginError.value = ''
})

async function selectEntry(admin: boolean) {
  if (admin === administrator.value || authStore.loading) return
  const query = { ...route.query }
  if (admin) query.entry = 'administrator'
  else delete query.entry
  await router.replace({ query })
}

onMounted(() => {
  const panel = loginPanel.value
  if (!panel) return

  panel.querySelectorAll<HTMLElement>('[data-login-motion="reveal"]').forEach((element, index) => {
    play(element, [
      { opacity: 0.5, transform: 'translateY(6px)' },
      { opacity: 1, transform: 'translateY(0)' },
    ], {
      duration: erpMotion.duration.reveal,
      delay: index * erpMotion.stagger,
      easing: erpMotion.easing.enter,
    })
  })

  const scan = panel.querySelector<HTMLElement>('[data-login-motion="scan"]')
  if (scan) {
    play(scan, [{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], {
      duration: erpMotion.duration.reveal,
      easing: erpMotion.easing.enter,
    })
  }

})

async function login() {
  if (authStore.loading || !username.value || !loginPassword.value) return
  finishAll()
  loginError.value = ''
  try {
    const user = await authStore.login({ username: username.value, password: loginPassword.value })
    const target = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    const resolved = target.startsWith('/') && !target.startsWith('//') ? router.resolve(target) : null
    if (resolved?.meta.requiresAuth && !user.permissions.includes(ADMIN_ACCOUNTS)) {
      const grants = resolved.meta.permissions as string[] | undefined
      if ((!grants?.length || authStore.hasPermission(grants)) &&
          (!user.department_code || resolved.meta.departmentCode === user.department_code)) {
        await router.replace(resolved.fullPath)
        return
      }
    }
    await router.replace(getDefaultDashboardPath(user))
  } catch (error) {
    const detail = getApiErrorDetail(error)
    if (detail?.code === 'http_401') manualLogin.value = true
    loginError.value = showActionError(error, '用户名或密码不正确')
    password.value = ''
  }
}
</script>

<template>
  <main class="login-page">
    <div class="login-masthead">
      <span class="brand-mark">ZZ</span><strong>ZZ ERP</strong><span class="masthead-caption">制造业务工作台</span>
      <RouterLink class="blueprint-entry card-motion" :to="{ name: 'go-live-blueprint' }">
        <AppIcon name="plans" />上线蓝图计划
      </RouterLink>
    </div>
    <section ref="loginPanel" class="login-panel card-motion">
      <div class="login-introduction" data-login-motion="reveal">
        <span class="intro-label">协同生产</span>
        <h1>从产品资料，<br>到每道工序。</h1>
        <p>从工程设计到生产交付，<br class="desktop-break">跟踪每笔订单与物料。</p>
        <ol class="workflow-preview" aria-label="业务协作流程">
          <li><span>01</span><div><strong>建立产品工程</strong><small>产品、BOM 与路线</small></div></li>
          <li><span>02</span><div><strong>安排生产计划</strong><small>客户订单与产品计划数</small></div></li>
          <li><span>03</span><div><strong>协同部门生产</strong><small>工序任务与物料交接</small></div></li>
        </ol>
        <span class="intro-rule" data-login-motion="scan" aria-hidden="true" />
        <p class="intro-footnote">按部门分工协作。</p>
      </div>
      <div class="account-directory">
        <div class="login-choices" data-login-motion="reveal">
          <ElButton :type="administrator ? 'default' : 'primary'" plain :aria-pressed="!administrator" @click="selectEntry(false)">部门账户</ElButton>
          <ElButton :type="administrator ? 'primary' : 'default'" plain :aria-pressed="administrator" @click="selectEntry(true)">系统管理员</ElButton>
        </div>
        <div class="account-heading" data-login-motion="reveal"><h2>{{ administrator ? '系统管理员登录' : '部门账户登录' }}</h2></div>
        <ElForm class="login-form" label-position="top" :disabled="authStore.loading" @submit.prevent="login">
          <ElFormItem v-if="administrator" label="账户">
            <ElInput :model-value="username" autocomplete="username" readonly />
          </ElFormItem>
          <template v-else>
            <LoadErrorAlert :message="optionsError" title="部门账户加载失败" :loading="optionsLoading" @retry="loadOptions" />
            <ElFormItem label="部门">
              <ElSelect v-model="department" filterable placeholder="请选择部门" :loading="optionsLoading" :disabled="!!optionsError">
                <ElOption v-for="item in departments" :key="item.code" :value="item.code" :label="item.name" />
              </ElSelect>
            </ElFormItem>
            <ElFormItem label="账户">
              <ElSelect v-model="account" filterable :disabled="!department || optionsLoading || !!optionsError"
                :placeholder="!department ? '请先选择部门' : '请选择账户'" no-data-text="暂无可登录账户">
                <ElOption v-for="item in accounts" :key="item.username" :value="item.username" :label="`${item.name} · ${item.username}`" />
              </ElSelect>
            </ElFormItem>
          </template>
          <ElFormItem v-if="manualLogin" label="密码">
            <ElInput v-model="password" type="password" show-password autocomplete="current-password" maxlength="100"
              placeholder="输入密码" :disabled="!username" />
          </ElFormItem>
          <p v-if="loginError" class="login-error" role="alert">{{ loginError }}</p>
          <ElButton native-type="submit" type="primary" :loading="authStore.loading" :disabled="!username || !loginPassword">登录</ElButton>
        </ElForm>
      </div>
    </section>
    <footer class="login-footer">ZZ ERP <span>工程 · 计划 · 生产</span></footer>
  </main>
</template>

<style scoped>
.login-page { min-height: 100dvh; padding: 32px 48px 24px; max-width: 1440px; margin: auto; }
.login-masthead { display: flex; align-items: center; gap: 12px; font-size: 18px; }
.masthead-caption { border-left: 1px solid var(--erp-border-strong); padding-left: 16px; margin-left: 4px; color: var(--erp-text-muted); font-size: 12px; }
.blueprint-entry { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; margin-left: auto; padding: 8px 14px; border: 1px solid var(--erp-border); border-radius: var(--erp-radius); background: var(--erp-surface); color: var(--erp-primary); font-size: 14px; font-weight: 600; white-space: nowrap; }
.brand-mark { display: grid; place-items: center; width: 40px; height: 40px; background: var(--erp-primary); color: var(--erp-on-primary); border-radius: 12px; font-size: 16px; font-weight: 700; }
.login-panel { display: grid; grid-template-columns: minmax(280px, .85fr) minmax(0, 1.5fr); max-width: 1120px; margin: 64px auto 48px; border: 1px solid var(--erp-border); border-radius: 12px; background: var(--erp-surface); box-shadow: var(--erp-shadow-sm); overflow: hidden; }
.login-introduction { padding: 48px 32px; background: var(--erp-primary-soft); }
.intro-label { color: var(--erp-primary); font-size: 12px; font-weight: 500; letter-spacing: .08em; }
h1 { margin: 24px 0 16px; font-size: 36px; line-height: 1.3; font-weight: 600; letter-spacing: -.035em; }
.login-introduction > p { color: var(--erp-text-muted); font-size: 14px; line-height: 1.8; }
.workflow-preview { display: grid; gap: 28px; list-style: none; padding: 0; margin: 48px 0; }
.workflow-preview li { display: flex; align-items: center; gap: 16px; }
.workflow-preview li > span { display: grid; place-items: center; width: 36px; height: 36px; border: 1px solid var(--el-color-primary-light-8); border-radius: 8px; background: var(--erp-surface); color: var(--erp-primary); font-size: 12px; font-weight: 600; }
.workflow-preview strong { display: block; font-size: 14px; font-weight: 500; }.workflow-preview small { display: block; color: var(--erp-text-muted); font-size: 12px; margin-top: 4px; }
.intro-rule { display: block; height: 1px; background: var(--el-color-primary-light-8); transform-origin: left; }
.login-introduction .intro-footnote { margin-top: 20px; font-size: 12px; }
.account-directory { min-width: 0; padding: 40px; }

.login-choices { display: flex; gap: 6px; margin-bottom: 24px; }
.login-choices :deep(.el-button + .el-button) { margin-left: 0; }
.account-heading h2 { margin: 0 0 22px; font-size: 24px; }
.login-form { max-width: 430px; }
.login-form :deep(.el-select) { width: 100%; }
.login-form > .el-button { width: 100%; margin-top: 12px; }
.login-error { color: var(--el-color-danger); }
.login-footer { display: flex; gap: 16px; justify-content: center; color: var(--erp-text-muted); font-size: 12px; }.login-footer span { padding-left: 16px; border-left: 1px solid var(--erp-border); }
@media (max-width: 760px) { .login-page { padding: 24px 16px; }.login-panel { grid-template-columns: 1fr; margin: 32px 0; }.login-introduction, .account-directory { padding: 24px; } h1 { font-size: 30px; margin-top: 16px; }.workflow-preview, .intro-rule, .intro-footnote, .desktop-break { display: none; } }
@media (max-width: 480px) { .masthead-caption { display: none; } }
</style>
