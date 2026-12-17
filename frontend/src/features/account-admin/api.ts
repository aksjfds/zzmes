import { service } from '@/api/request'
import type { UserProfile } from '@/types/auth'

export type AccountPosition = 'supervisor' | 'clerk'
export type ManagedAccount = UserProfile & {
  enabled: boolean
  has_password: boolean
  revision: number
  uses_default_permissions: boolean
}
export type OperationPermission = { code: string; label: string; group: string }
export type AccountDepartment = {
  code: string
  name: string
  permissions: OperationPermission[]
  basic_permission_groups: { label: string; codes: string[] }[]
  supervisor: string[]
  clerk: string[]
  workshops: { code: string; name: string; department_code: string; group_code: string | null }[]
  operation_nodes: { code: string; name: string; department_code: string; group_code: string | null; workshop_code: string | null }[]
}
export type AccountDirectory = { accounts: ManagedAccount[]; departments: AccountDepartment[] }
type AccountCreate = { scope_node_code?: string; username: string; name: string; department: string; position: AccountPosition; password: string }
type AccountUpdate = {
  name: string
  password: string | null
  revision: number
}

const path = '/admin/accounts'
const accountPath = (id: number) => `${path}/${id}`

export const loadAccounts = async () => (await service.get<AccountDirectory>(path)).data
export const createAccount = async (payload: AccountCreate) =>
  (await service.post<ManagedAccount>(path, payload)).data
export const updateAccount = async (id: number, payload: AccountUpdate) =>
  (await service.put<ManagedAccount>(accountPath(id), payload)).data
export const setAccountState = async (account: ManagedAccount, enabled: boolean) =>
  (await service.put<ManagedAccount>(`${accountPath(account.id)}/state`, { enabled, revision: account.revision })).data
export const setAccountPermissions = async (account: ManagedAccount, permissions: string[] | null, scopeNodeCode?: string) =>
  (await service.put<ManagedAccount>(`${accountPath(account.id)}/permissions`, {
    permissions, scope_node_code: scopeNodeCode, revision: account.revision,
  })).data
