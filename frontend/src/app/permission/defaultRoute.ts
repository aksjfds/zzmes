import type { UserProfile } from '@/shared/types/auth'
import {
  ADMIN_ACCOUNTS, SALES_WORKSPACE_PERMISSIONS, PLAN_PERMISSIONS, PRODUCT_PERMISSIONS, PROGRESS_VIEW_PERMISSIONS,
  DEPARTMENT_REPORT_PERMISSIONS, DEPARTMENT_WORKSPACE_PERMISSIONS, WORKSHOP_CATALOG_PERMISSIONS,
} from './constants'

export function getDefaultDashboardPath(user?: UserProfile | null) {
  if (!user) return '/login'
  if (user.permissions.includes(ADMIN_ACCOUNTS)) return '/admin/accounts'
  if (user.department_code === 'purchase') return '/forbidden'
  if (user.department_code) {
    const path = `/departments/${encodeURIComponent(user.department_code)}`
    if (user.permissions.some(permission => DEPARTMENT_WORKSPACE_PERMISSIONS.includes(permission))) return `${path}/work-orders`
    if (user.permissions.some(permission => WORKSHOP_CATALOG_PERMISSIONS.includes(permission))) return `${path}/catalog`
    if (user.permissions.some(permission => DEPARTMENT_REPORT_PERMISSIONS.includes(permission))) return `${path}/reports`
    return '/forbidden'
  }
  if (user.role === 'business' && user.permissions.some(code => SALES_WORKSPACE_PERMISSIONS.includes(code))) return '/sales-dispatch'
  if (user.role === 'business' && user.permissions.some(code => DEPARTMENT_REPORT_PERMISSIONS.includes(code))) return '/business/reports'
  if (user.permissions.includes(PLAN_PERMISSIONS.view) || user.permissions.includes(PLAN_PERMISSIONS.preparationView)) return '/production-plans'
  if (user.permissions.includes('order:view')) return '/customer-orders'
  if (user.permissions.some(permission => PROGRESS_VIEW_PERMISSIONS.includes(permission))) return '/department-work-orders'
  if (user.permissions.includes('sales:view')) return '/sales-dispatch'
  if (user.permissions.includes(PRODUCT_PERMISSIONS.view)) return '/products'
  return '/forbidden'
}
