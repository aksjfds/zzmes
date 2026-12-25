<script setup lang="ts">
import { showActionError } from '@/shared/feedback/actionMessage'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/app/stores/auth'
import {
  ADMIN_ACCOUNTS, SALES_WORKSPACE_PERMISSIONS, PRODUCT_PERMISSIONS, PLAN_PERMISSIONS, DEPARTMENT_REPORT_PERMISSIONS,
  DEPARTMENT_WORKSPACE_PERMISSIONS, PROGRESS_VIEW_PERMISSIONS, WORKSHOP_CATALOG_PERMISSIONS,
} from '@/app/permission/constants'
import { getDefaultDashboardPath } from '@/app/permission/defaultRoute'
import { lessonsFor, LessonPractice, RequestPractice } from '@/features/practice'
import { useHandoffScanner } from '@/features/handoffs'
import { DetailDialog } from '@/shared/dialog'
import AppIcon from '@/shared/icons/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const scanNotice = useHandoffScanner()
const practice = ref('')
const attempt = ref(0)
const lessons = computed(() => lessonsFor(auth.user))
const activeLesson = computed(() => lessons.value.find(item => item.id === practice.value))
watch([() => auth.user, () => route.fullPath, lessons], () => { practice.value = '' })
const leaving = ref(false)
const sidebarCollapsed = ref(false)
const links = computed(() => {
  if (auth.hasPermission(ADMIN_ACCOUNTS)) return [
    { path: '/admin/accounts', label: '账户管理', icon: 'products' as const },
  ]
  const department = auth.user?.department_code
  if (department === 'purchase') return []
  if (department) {
    return [
      ...(auth.hasPermission(DEPARTMENT_WORKSPACE_PERMISSIONS) ? [{ path: `/departments/${encodeURIComponent(department)}/work-orders`, label: '工作台', icon: 'progress' as const }] : []),
      ...(auth.hasPermission(DEPARTMENT_REPORT_PERMISSIONS) ? [{ path: `/departments/${encodeURIComponent(department)}/reports`, label: '报表', icon: 'plans' as const }] : []),
      ...(auth.hasPermission(WORKSHOP_CATALOG_PERMISSIONS) ? [{ path: `/departments/${encodeURIComponent(department)}/catalog`, label: department === 'outsource' ? '加工商与工艺' : '工人与工艺', icon: 'products' as const }] : []),
    ]
  }
  if (auth.user?.role === 'business') {
    return [
      ...(auth.hasPermission(SALES_WORKSPACE_PERMISSIONS)
        ? [{ path: getDefaultDashboardPath(auth.user), label: '工作台', icon: 'progress' as const }] : []),
      ...(auth.hasPermission(DEPARTMENT_REPORT_PERMISSIONS)
        ? [{ path: '/business/reports', label: '报表', icon: 'plans' as const }] : []),
    ]
  }
  return [
    ...(auth.hasPermission('sales:view') ? [{ path: '/sales-dispatch', label: '销售出库', icon: 'plans' as const }] : []),
    ...(auth.hasPermission('order:view') ? [{ path: '/customer-orders', label: '客户订单', icon: 'plans' as const }] : []),
    ...(auth.hasPermission(PRODUCT_PERMISSIONS.view) ? [{ path: '/products', label: '工程资料', icon: 'products' as const }] : []),
    ...(auth.hasPermission([PLAN_PERMISSIONS.view, PLAN_PERMISSIONS.preparationView]) ? [
      { path: '/production-plans', label: '生产计划', icon: 'plans' as const },
    ] : []),
    ...(auth.hasPermission([PLAN_PERMISSIONS.reportView, PLAN_PERMISSIONS.report])
      ? [{ path: '/pmc/reports', label: '报表', icon: 'plans' as const }] : []),
    ...(auth.hasPermission(PROGRESS_VIEW_PERMISSIONS) ? [{ path: '/department-work-orders', label: '生产进度', icon: 'progress' as const }] : []),
  ]
})
const current = computed(() => {
  if (auth.user?.role === 'business' && route.path === '/customer-orders') return links.value[0]
  return links.value.find(link => route.path === link.path || route.path.startsWith(`${link.path}/`))
})
async function logout() {
  if (leaving.value) return
  leaving.value = true
  try {
    // Navigate first so the editor's unsaved-changes guard can cancel leaving.
    await auth.logout(async () => !await router.push('/login'))
  } catch (cause) {
    showActionError(cause, '退出未完成，请重试')
  } finally { leaving.value = false }
}
</script>

<template>
  <RequestPractice v-if="activeLesson?.title === '申请领料'" :key="attempt" @restart="attempt++" @exit="practice = ''" />
  <LessonPractice v-else-if="activeLesson" :lesson="activeLesson" :key="attempt" @restart="attempt++" @exit="practice = ''" />
  <div class="workspace" :inert="!!activeLesson" :class="{ 'is-sidebar-collapsed': sidebarCollapsed }">
    <DetailDialog v-if="scanNotice" class="scan-notice" title="扫码提示" size="xs" @close="scanNotice = ''">
      <ElAlert :title="scanNotice" type="warning" show-icon :closable="false" />
    </DetailDialog>
    <a class="skip-link" href="#workspace-content">跳转到主要内容</a>
    <aside id="workspace-sidebar" class="workspace-sidebar">
      <RouterLink :to="getDefaultDashboardPath(auth.user)" class="workspace-brand" aria-label="ZZMES 工作台首页">
        <img class="brand-symbol" src="/favicon.svg" alt="" width="40" height="40">
        <span class="brand-text">ZZMES</span>
      </RouterLink>
      <div class="nav-label">工作空间</div>
      <nav aria-label="主要导航">
        <RouterLink v-for="link in links" :key="link.path" :to="link.path" class="nav-item" :class="{ 'is-current': current?.path === link.path }" :aria-label="link.label" :title="sidebarCollapsed ? link.label : undefined" :aria-current="current?.path === link.path ? 'page' : undefined">
          <AppIcon :name="link.icon" /><span class="nav-text">{{ link.label }}</span><AppIcon v-if="current?.path === link.path" name="arrow" class="nav-arrow" />
        </RouterLink>
      </nav>
    </aside>
    <div class="workspace-body">
      <header class="workspace-topbar">
        <div class="workspace-context"><ElButton text class="sidebar-toggle" :aria-expanded="!sidebarCollapsed" aria-controls="workspace-sidebar" :aria-label="sidebarCollapsed ? '展开侧栏' : '收起侧栏'" :title="sidebarCollapsed ? '展开侧栏' : '收起侧栏'" @click="sidebarCollapsed = !sidebarCollapsed"><AppIcon name="arrow" :class="{ 'points-left': !sidebarCollapsed }" /></ElButton><span>{{ auth.user?.role === 'business' ? '业务部' : '工作台' }}</span><AppIcon name="arrow" /><strong>{{ current?.label || '访问权限' }}</strong></div>
        <div class="workspace-account">
          <ElDropdown v-if="lessons.length" trigger="click" :max-height="420" @command="practice = $event">
            <ElButton text type="primary">操作引导</ElButton>
            <template #dropdown><ElDropdownMenu>
              <ElDropdownItem v-for="(item,i) in lessons" :key="item.id" :command="item.id"
                :divided="i > 0 && item.tab !== lessons[i-1]?.tab">
                <span class="lesson-tab">{{ item.tab }}</span><span>{{ item.title }}</span>
              </ElDropdownItem>
            </ElDropdownMenu></template>
          </ElDropdown>
          <span class="user-avatar" aria-hidden="true">{{ auth.user?.name?.slice(0, 1) || '用' }}</span><span class="user-name">{{ auth.user?.name || auth.user?.username }}</span><ElButton text :loading="leaving" @click="logout"><AppIcon name="logout" /><span>退出</span></ElButton></div>
      </header>
      <div id="workspace-content" class="workspace-content" tabindex="-1"><slot /></div>
    </div>
  </div>
</template>

<style scoped>
.lesson-tab { color: var(--erp-text-muted); min-width: 84px; font-size: 12px; margin-right: 12px; }
.workspace { display: grid; grid-template-columns: 224px minmax(0, 1fr); min-height: 100dvh; }
.workspace.is-sidebar-collapsed { grid-template-columns: 72px minmax(0, 1fr); }
.is-sidebar-collapsed .workspace-sidebar { padding-inline: 12px; }
.is-sidebar-collapsed .brand-text, .is-sidebar-collapsed .nav-label, .is-sidebar-collapsed .nav-text, .is-sidebar-collapsed .nav-arrow { display: none; }
.is-sidebar-collapsed .workspace-brand { justify-content: center; padding: 0; }
.is-sidebar-collapsed nav { margin-top: 32px; }
.is-sidebar-collapsed .nav-item { justify-content: center; padding-inline: 12px; }
.workspace-sidebar { position: sticky; top: 0; height: 100dvh; padding: 28px 16px 24px; display: flex; flex-direction: column; border-right: 1px solid var(--erp-border); background: var(--erp-surface); }
.workspace-brand { min-height: 44px; display: flex; gap: 12px; align-items: center; padding: 0 12px; color: var(--erp-text); font-size: 19px; font-weight: 700; letter-spacing: -.02em; }
.brand-symbol { flex: none; }
.nav-label { margin: 48px 16px 12px; font-size: 11px; font-weight: 600; color: var(--erp-text-muted); letter-spacing: .12em; }
nav { display: grid; gap: 8px; }
.nav-item { display: flex; min-height: 48px; align-items: center; gap: 12px; padding: 12px 16px; border-radius: 8px; color: var(--erp-text-secondary); font-size: 14px; font-weight: 500; }
.nav-item.is-current { background: var(--erp-primary-soft); color: var(--erp-primary); }
.nav-arrow { width: 14px; height: 14px; margin-left: auto; }
.workspace-body { min-width: 0; }
.workspace-topbar { display: flex; justify-content: space-between; align-items: center; gap: 16px; min-height: 64px; padding: 8px 32px; border-bottom: 1px solid var(--erp-border); background: var(--erp-surface); }
.workspace-context, .workspace-account { display: flex; align-items: center; gap: 12px; font-size: 13px; }
.workspace-context { min-width: 0; color: var(--erp-text-muted); }
.workspace-context svg { width: 12px; height: 12px; }
.workspace-context strong { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--erp-text-secondary); font-weight: 500; }
.workspace-context .sidebar-toggle { width: 44px; min-height: 44px; padding: 10px; flex-shrink: 0; }
.sidebar-toggle :deep(svg) { width: 18px; height: 18px; }
.sidebar-toggle :deep(.points-left) { transform: rotate(180deg); }
.user-avatar { display: grid; place-items: center; width: 32px; height: 32px; border: 1px solid var(--erp-border); border-radius: 50%; color: var(--erp-primary); background: var(--erp-primary-soft); font-size: 12px; font-weight: 600; }
.workspace-account :deep(.el-button > span) { gap: 8px; }
.skip-link { position: fixed; top: -100px; left: 16px; z-index: 5000; padding: 12px 24px; border-radius: 8px; background: var(--erp-surface); }
.skip-link:focus { top: 12px; }
@media (hover: hover) and (pointer: fine) { .nav-item:hover { background: var(--erp-surface-muted); color: var(--erp-primary); } .nav-item.is-current:hover { background: var(--erp-primary-soft); } }
@media (max-width: 1000px) { .workspace { grid-template-columns: 192px minmax(0, 1fr); } .workspace-topbar { padding-inline: 24px; } }
@media (max-width: 760px) {
  .workspace { display: block; }
  .is-sidebar-collapsed .workspace-sidebar { display: none; }
  .workspace-sidebar { position: static; height: auto; padding: 16px 16px 0; border-right: 0; border-bottom: 1px solid var(--erp-border); }
  .workspace-brand { padding: 0; font-size: 18px; }
  .nav-label, .nav-arrow { display: none; }
  nav { display: flex; overflow-x: auto; gap: 8px; margin-top: 16px; padding-bottom: 12px; }
  .nav-item { flex-shrink: 0; min-height: 44px; padding: 10px 12px; }
  .workspace-topbar { min-height: 56px; padding: 8px 16px; }
  .workspace-account { gap: 8px; } .user-name { max-width: 100px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
}
@media (max-width: 400px) { .workspace-context > span, .workspace-context > svg, .user-avatar { display: none; } .user-name { max-width: 64px; } .workspace-context { gap: 8px; } }
</style>
