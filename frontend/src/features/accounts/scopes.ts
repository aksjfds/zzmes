import type { AccountDepartment, AccountScope } from './api'

const office = new Set(['pmc', 'engineering', 'business'])
export function needsScopes(department?: AccountDepartment) {
  return !!department && !office.has(department.code)
}

export function scopeOptions(department: AccountDepartment) {
  return department.code === 'warehouse' ? department.warehouses : department.operation_nodes
}

export function scopeSummary(department: AccountDepartment | undefined, scopes: AccountScope[]) {
  if (!department || !needsScopes(department)) return '—'
  const names = new Map(scopeOptions(department).map(item => [item.code, item.name]))
  return scopes.map(scope => names.get(scope.scope_code) ?? scope.scope_code).join('、') || '未授权'
}
