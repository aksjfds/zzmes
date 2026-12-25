import { createRouter, createWebHistory } from 'vue-router'
import { departmentRoutes } from './departments'
import { setupRouterGuard } from '@/app/permission/guard'
import { ADMIN_ACCOUNTS, SALES_WORKSPACE_PERMISSIONS, PLAN_PERMISSIONS, PRODUCT_PERMISSIONS, PROGRESS_VIEW_PERMISSIONS } from '@/app/permission/constants'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: '/login' },
    {
      path: '/login',
      name: 'login',
      component: () => import('@/app/views/LoginView.vue'),
    },
    {
      path: '/go-live-blueprint',
      name: 'go-live-blueprint',
      component: () => import('@/features/go-live-blueprint/GoLiveBlueprintView.vue'),
    },
    {
      path: '/forbidden',
      name: 'forbidden',
      component: () => import('@/app/views/ForbiddenView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/production-plans',
      name: 'production-plans',
      component: () => import('@/features/planning/ProductionPlansView.vue'),
      meta: { requiresAuth: true, permissions: [PLAN_PERMISSIONS.view, PLAN_PERMISSIONS.preparationView] },
    },
    {
      path: '/department-work-orders',
      name: 'department-work-orders',
      component: () => import('@/features/workspace').then(module => module.ProductionProgressView),
      meta: { requiresAuth: true, permissions: PROGRESS_VIEW_PERMISSIONS },
    },
    { path: '/sales-dispatch', name: 'sales-dispatch', component: () => import('@/features/shipments/SalesDispatchView.vue'), meta: { requiresAuth: true, permissions: SALES_WORKSPACE_PERMISSIONS } },
    { path: '/customer-orders', name: 'customer-orders', component: () => import('@/features/orders/CustomerOrdersView.vue'), meta: { requiresAuth: true, permissions: ['order:view'] } },
    { path: '/admin', redirect: '/admin/accounts' },
    { path: '/admin/permissions', redirect: '/admin/accounts' },
    {
      path: '/admin/accounts',
      name: 'admin-accounts',
      component: () => import('@/features/accounts/AccountAdminView.vue'),
      meta: { requiresAuth: true, permissions: [ADMIN_ACCOUNTS] },
    },
    ...departmentRoutes,
    { path: '/departments/:departmentCode/work-orders', redirect: '/forbidden' },
    {
      path: '/products',
      name: 'engineering-products',
      component: () => import('@/features/engineering/views/EngineeringProductsView.vue'),
      meta: { requiresAuth: true, permissions: [PRODUCT_PERMISSIONS.view] },
    },
    {
      path: '/products/new',
      name: 'engineering-product-create',
      component: () => import('@/features/engineering/views/EngineeringProductEditorView.vue'),
      meta: { requiresAuth: true, permissions: [PRODUCT_PERMISSIONS.add] },
    },
    {
      path: '/products/detail',
      name: 'engineering-product-edit',
      component: () => import('@/features/engineering/views/EngineeringProductEditorView.vue'),
      meta: { requiresAuth: true, permissions: [PRODUCT_PERMISSIONS.view] },
    },
  ],
})

if (import.meta.env.DEV) {
  router.addRoute({
    path: '/test',
    name: 'print-samples',
    component: () => import('@/playground/TestSamplesView.vue'),
  })
}

setupRouterGuard(router)

export default router
