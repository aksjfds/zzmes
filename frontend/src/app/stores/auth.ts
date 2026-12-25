import { invalidateQueries } from '@/shared/api/queryReuse'
import { computed, ref, watch } from 'vue'
import { isAxiosError } from 'axios'
import { defineStore } from 'pinia'
import { login as loginApi, logout as logoutApi, queryCurrentUser } from '@/shared/api/auth'
import type { LoginPayload, UserProfile } from '@/shared/types/auth'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserProfile | null>(null)
  watch(user, invalidateQueries, { flush: 'sync', deep: true })
  const loading = ref(false)
  const initialized = ref(false)
  const endingSession = ref(false)

  const isLoggedIn = computed(() => Boolean(user.value))
  const permissions = computed(() => user.value?.permissions ?? [])

  function setUser(profile: UserProfile) {
    user.value = profile
  }

  async function login(payload: LoginPayload) {
    loading.value = true

    try {
      const profile = await loginApi(payload)
      setUser(profile)
      initialized.value = true
      return profile
    } finally {
      loading.value = false
    }
  }

  async function refreshUser() {
    try {
      const profile = await queryCurrentUser()
      user.value = profile
      return profile
    } catch (error) {
      if (isAxiosError(error) && error.response?.status === 401) {
        user.value = null
        return null
      }
      throw error
    } finally {
      initialized.value = true
    }
  }

  async function logout(leave?: () => Promise<boolean>) {
    endingSession.value = true
    try {
      if (leave && !await leave()) return
      try {
        await logoutApi()
      } finally {
        user.value = null
        initialized.value = true
      }
    } finally {
      endingSession.value = false
    }
  }

  function clearSession() {
    user.value = null
    initialized.value = true
  }

  function hasPermission(permission?: string | string[]) {
    if (!permission) {
      return true
    }

    const requiredPermissions = Array.isArray(permission) ? permission : [permission]
    return requiredPermissions.some((item) => permissions.value.includes(item))
  }

  return {
    clearSession,
    endingSession,
    hasPermission,
    initialized,
    isLoggedIn,
    loading,
    login,
    logout,
    permissions,
    refreshUser,
    user,
  }
})
