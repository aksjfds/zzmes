import type { RouteRecordRaw } from 'vue-router'
import { DEPARTMENT_REPORT_PERMISSIONS, DEPARTMENT_WORKSPACE_PERMISSIONS, WORKSHOP_CATALOG_PERMISSIONS } from '@/permission/constants'

const views = {
  stamp: () => import('@/features/department-stamp').then(module => module.DepartmentView),
  machining: () => import('@/features/department-machining').then(module => module.DepartmentView),
  polishing: () => import('@/features/department-surface').then(module => module.DepartmentView),
  outsource: () => import('@/features/department-outsource').then(module => module.DepartmentView),
  assembly: () => import('@/features/department-assembly').then(module => module.DepartmentView),
  qc: () => import('@/features/department-qc').then(module => module.DepartmentView),
  warehouse: () => import('@/features/department-warehouse').then(module => module.DepartmentView),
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
    component: () => import('@/features/workshop-catalog').then(module => module.WorkshopCatalogView),
    props: { departmentCode: code },
    meta: { departmentCode: code, requiresAuth: true, permissions: WORKSHOP_CATALOG_PERMISSIONS },
  })),
  ...Object.keys(views).map(code => ({
    path: `/departments/${code}/catalog`,
    name: `department-${code}-catalog`,
    component: () => import('@/features/workshop-catalog').then(module => module.WorkshopCatalogView),
    props: { departmentCode: code },
    meta: { departmentCode: code, requiresAuth: true, permissions: WORKSHOP_CATALOG_PERMISSIONS },
  })),
  {
    path: '/departments/warehouse/sales',
    name: 'warehouse-sales',
    component: () => import('@/features/production-plans').then(module => module.SalesDispatchView),
    meta: { requiresAuth: true, departmentCode: 'warehouse', permissions: ['sales:records'] },
  },
  ...Object.keys(views).filter(code => code !== 'warehouse' && code !== 'outsource').map(code => ({
    path: `/departments/${code}/reports`,
    name: `department-${code}-reports`,
    component: () => import('@/features/production-plans').then(module => module.DepartmentReportsView),
    props: { departmentCode: code },
    meta: { departmentCode: code, requiresAuth: true, permissions: DEPARTMENT_REPORT_PERMISSIONS },
  })),
]
