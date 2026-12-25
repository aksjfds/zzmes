import type { AccountDepartment, AccountScope } from './api'

const office = new Set(['pmc', 'engineering', 'business'])
export function needsScopes(department?: AccountDepartment) {
  return !!department && !office.has(department.code)
}

export function scopeName(department: AccountDepartment, scope: AccountScope) {
  const code = scope.scope_code
  switch (scope.scope_type) {
    case 'department': return '本部门全部'
    case 'operation': {
      const node = department.operation_nodes.find(item => item.code === code)
      return node ? node.name + (node.group_code ? '组' : '') : code
    }
    case 'workshop': {
      const workshop = department.workshops.find(item => item.code === code)
      return workshop ? workshop.name + '车间' : code
    }
    case 'warehouse': return department.warehouses.find(item => item.code === code)?.name ?? code
  }
}

export function scopeSummary(department: AccountDepartment | undefined, scopes: AccountScope[]) {
  if (!department || !needsScopes(department)) return '本部门'
  return scopes.map(scope => scopeName(department, scope)).join('、') || '未授权'
}
