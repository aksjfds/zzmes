import type { RouteRecordRaw } from 'vue-router'
import { PLAN_PERMISSIONS, DEPARTMENT_REPORT_PERMISSIONS, DEPARTMENT_WORKSPACE_PERMISSIONS, WORKSHOP_CATALOG_PERMISSIONS } from '@/app/permission/constants'

const views = {
  stamp: () => import('@/features/departments/stamp').then(module => module.DepartmentView),
  machining: () => import('@/features/departments/machining').then(module => module.DepartmentView),
  polishing: () => import('@/features/departments/surface').then(module => module.DepartmentView),
  outsource: () => import('@/features/departments/outsource').then(module => module.DepartmentView),
  assembly: () => import('@/features/departments/assembly').then(module => module.DepartmentView),
  qc: () => import('@/features/departments/qc').then(module => module.DepartmentView),
  warehouse: () => import('@/features/departments/warehouse').then(module => module.DepartmentView),
}

const workOrderRoutes: RouteRecordRaw[] = Object.entries(views).map(([code, component]) => ({
  path: `/departments/${code}/work-orders`,
  name: `department-${code}`,
  component,
  meta: { departmentCode: code, requiresAuth: true, permissions: DEPARTMENT_WORKSPACE_PERMISSIONS },
}))


export const departmentRoutes: RouteRecordRaw[] = [
  ...workOrderRoutes,
  ...Object.keys(views).map(code => ({
    path: `/departments/${code}/catalog`,
    name: `department-${code}-catalog`,
    component: () => import('@/features/workshop').then(module => module.WorkshopCatalogView),
    props: { departmentCode: code },
    meta: { departmentCode: code, requiresAuth: true, permissions: WORKSHOP_CATALOG_PERMISSIONS },
  })),
  {
    path: '/departments/warehouse/sales',
    name: 'warehouse-sales',
    component: () => import('@/features/shipments/SalesDispatchView.vue'),
    meta: { requiresAuth: true, departmentCode: 'warehouse', permissions: ['sales:records'] },
  },
  ...['pmc', 'business'].map(code => ({
    path: `/${code}/reports`,
    name: `${code}-reports`,
    component: () => import('@/features/reports').then(module => module.DepartmentReportsView),
    props: { departmentCode: code },
    meta: { requiresAuth: true, permissions: code === 'pmc'
      ? [PLAN_PERMISSIONS.reportView, PLAN_PERMISSIONS.report] : DEPARTMENT_REPORT_PERMISSIONS },
  })),
  ...Object.keys(views).map(code => ({
    path: `/departments/${code}/reports`,
    name: `department-${code}-reports`,
    component: () => import('@/features/reports').then(module => module.DepartmentReportsView),
    props: { departmentCode: code },
    meta: { departmentCode: code, requiresAuth: true, permissions: DEPARTMENT_REPORT_PERMISSIONS },
  })),
]
