import { service } from '@/api/request'

export type SetScope = { kind: 'department' | 'group'; code: string; label: string }
export type ProcessSetOption = {
  id: number; set_version: string; scope_kind: SetScope['kind']; scope_code: string
  members: { process_code: string; process_name: string; unit_price: string }[]
}
export type SetProcess = {
  code: string; name: string; workshop_code: string | null; workshop_name: string; group_code: string | null
}
export type SetMember = { key: number; process: SetProcess; price: string }
const path = '/products/process-sets'

export type ProcessSetRecord = ProcessSetOption & { product_code: string; product_name: string }

export async function queryProcessSets(keyword: string, beforeId: number | undefined, signal: AbortSignal) {
  const { data } = await service.get<{ data: ProcessSetRecord[]; next_before_id: number | null }>(path, {
    params: { keyword, before_id: beforeId }, signal,
  })
  return data
}

export async function querySetScopes(): Promise<SetScope[]> {
  return (await service.get<SetScope[]>(path + '/scopes')).data
}

export async function querySetProcesses(scope: SetScope, keyword: string, after?: string) {
  const { data } = await service.get<{ data: SetProcess[]; next_code: string | null }>(path + '/processes', {
    catalogLookup: true,
    params: {
      keyword, after_code: after,
      scope_kind: scope.kind, scope_code: scope.code,
    },
  })
  return data
}

export function memberError(member: SetMember, scope: SetScope, requirePrice: boolean) {
  if (scope.kind === 'group' && member.process.group_code !== scope.code) return '工艺超出范围，请重选'
  if (!member.price) return requirePrice ? '请填写加工单价' : ''
  if (!/^\d+(\.\d+)?$/.test(member.price)) return '请填写非负单价'
  const [whole, fraction = ''] = member.price.split('.')
  if (whole!.length > 12) return '单价整数最多 12 位'
  if (fraction.length > 2) return '单价最多 2 位小数'
  return ''
}

export async function saveSetVersion(department: string, product: string, scope: SetScope, version: string, members: SetMember[]) {
  const { data } = await service.post<ProcessSetOption>(path, {
    department_code: department, scope_kind: scope.kind, scope_code: scope.code, set_version: version,
    members: members.map(member => ({ process_code: member.process.code, unit_price: member.price })),
  }, { params: { product_code: product } })
  return data
}
