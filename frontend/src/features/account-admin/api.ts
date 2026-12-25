import { service } from '@/api/request'
import type { UserProfile } from '@/types/auth'

export type AccountPosition = 'supervisor' | 'clerk'
export type AccountScope = {
  scope_type: 'department' | 'operation' | 'workshop' | 'warehouse'
  scope_code: string
}
type PermissionState = { permissions: string[]; scopes: AccountScope[] }
export type PermissionLog = {
  id: number
  user_id: number
  operator_id: number
  created_at: string
  before_state: PermissionState | null
  after_state: PermissionState
}
export type ManagedAccount = UserProfile & {
  scopes: AccountScope[]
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
  supervisor: string[]
  warehouses: { code: string; name: string }[]
  clerk: string[]
  workshops: { code: string; name: string; department_code: string; group_code: string | null }[]
  operation_nodes: { code: string; name: string; department_code: string; group_code: string | null; workshop_code: string | null }[]
}
export type AccountDirectory = { accounts: ManagedAccount[]; departments: AccountDepartment[]; permission_logs: PermissionLog[] }
type AccountCreate = { scopes: AccountScope[]; username: string; name: string; department: string; position: AccountPosition; password: string }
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
export const setAccountPermissions = async (account: ManagedAccount, permissions: string[] | null, scopes: AccountScope[]) =>
  (await service.put<ManagedAccount>(`${accountPath(account.id)}/permissions`, {
    permissions, scopes, revision: account.revision,
  })).data
