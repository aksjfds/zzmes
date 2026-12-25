<script setup lang="ts">
import '@/styles/global.css'
import { ConfirmDialog } from '@/shared/dialog'
import { computed } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useRoute } from 'vue-router'
import WorkspaceLayout from '@/layouts/WorkspaceLayout.vue'
import { zhCn } from 'element-plus/es/locales.mjs'
const route = useRoute()
const auth = useAuthStore()
// 授权范围变化时销毁旧页签，普通路由参数变化保留页面。
const accessKey = computed(() => {
  const user = auth.user
  return user && JSON.stringify([user.id, user.role, user.position, user.department_code,
    user.account_department, user.workshop_codes, user.operation_node_codes, user.warehouse_codes, user.permissions])
})
</script>

<template>
  <ElConfigProvider :locale="zhCn" :dialog="{ alignCenter: true }">
    <WorkspaceLayout v-if="route.meta.requiresAuth"><RouterView v-if="accessKey" :key="accessKey" /></WorkspaceLayout>
    <RouterView v-else />
    <ConfirmDialog />
  </ElConfigProvider>
</template>
