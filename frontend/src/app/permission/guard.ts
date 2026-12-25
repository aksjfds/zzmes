import { showActionError } from '@/shared/feedback/actionMessage'
import type { Router } from 'vue-router'
import { useAuthStore } from '@/app/stores/auth'
import { getDefaultDashboardPath } from './defaultRoute'

export function setupRouterGuard(router: Router) {
  router.beforeEach(async (to) => {
    const authStore = useAuthStore()

    if (to.meta.requiresAuth && !authStore.initialized) {
      try {
        await authStore.refreshUser()
      } catch (error) {
        showActionError(error, '登录校验失败')
        return false
      }
    }

    if (to.meta.requiresAuth && !authStore.isLoggedIn) {
      return {
        path: '/login',
        query: {
          redirect: to.fullPath,
        },
      }
    }

    if (to.path === '/login' && authStore.isLoggedIn && !authStore.endingSession) {
      return getDefaultDashboardPath(authStore.user)
    }

    if (authStore.user?.department_code && to.meta.requiresAuth
      && to.meta.departmentCode !== authStore.user.department_code
      && to.path !== '/forbidden') {
      return getDefaultDashboardPath(authStore.user)
    }

    if (to.name === 'sales-dispatch' && authStore.user?.role !== 'business' && !authStore.hasPermission('sales:view')) {
      return '/forbidden'
    }

    const permissions = to.meta.permissions as string[] | undefined
    if (permissions?.length && !authStore.hasPermission(permissions)) {
      return to.path === '/forbidden' ? true : '/forbidden'
    }

    return true
  })
}
