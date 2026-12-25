import type { LoginDepartmentOption, LoginPayload, UserProfile } from '@/shared/types/auth'
import { service } from './request'

export async function login(payload: LoginPayload) {
  const res = await service.post<{ data: UserProfile; csrfToken: string }>('/login', {
    username: payload.username.trim(),
    password: payload.password,
  })

  return res.data.data
}

export async function queryDepartmentLoginOptions() {
  const res = await service.get<LoginDepartmentOption[]>('/login-options')
  return res.data
}

export async function queryCurrentUser() {
  const res = await service.get<{ data: UserProfile | null; csrfToken?: string }>('/current_user')

  return res.data.data
}

export async function logout() {
  await service.post('/logout')
}
