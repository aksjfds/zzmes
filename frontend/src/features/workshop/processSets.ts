import { service } from '@/shared/api/request'
import { inspectionCodes, operationName } from '@/features/engineering'

export const inspectionChoices = [
  { value: 'self', label: '自检' },
  ...Object.entries(inspectionCodes).map(([label, value]) => ({ value, label })),
]

export function inspectionLabel(code: string | null, mainQC?: string | null) {
  if (code === null) return mainQC ? '主流程 · ' + operationName(mainQC) : '主流程质检'
  return code === 'self' ? '自检' : operationName(code)
}

export type SetScope = { kind: 'department' | 'group'; code: string; label: string }
export type ProcessSetOption = {
  id: number; set_version: string; scope_kind: SetScope['kind']; scope_code: string
  members: { process_code: string; process_name: string; unit_price: string; inspection_after: string | null; workshop_name?: string | null }[]
}
export type SetProcess = {
  code: string; name: string; workshop_code: string | null; workshop_name: string; group_code: string | null
}
export type SetMember = { key: number; process: SetProcess; price: string; inspection: string }
const path = '/products/process-sets'

export type ProcessSetRecord = ProcessSetOption & { product_code: string; product_name: string; locked: boolean }

export async function queryProcessSets(keyword: string, beforeId: number | undefined, signal: AbortSignal) {
  const { data } = await service.get<{ data: ProcessSetRecord[]; next_before_id: number | null }>(path, {
    params: { keyword, before_id: beforeId }, signal,
  })
  return data
}

export async function querySetScopes(): Promise<SetScope[]> {
  return (await service.get<SetScope[]>(path + '/scopes')).data
}

export async function queryNextOperations(product: string, scope: SetScope, signal: AbortSignal) {
  const { data } = await service.get<string[]>(path + '/next-operations', {
    params: { product_code: product, scope_kind: scope.kind, scope_code: scope.code },
    dialogLookup: true, signal,
  })
  return data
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

export async function saveSetVersion(department: string, product: string, scope: SetScope, version: string,
  members: SetMember[], endsAtMainQC: boolean, original?: ProcessSetRecord) {
  const payload = {
    department_code: department, scope_kind: scope.kind, scope_code: scope.code, set_version: version,
    members: members.map((member, index) => ({
      process_code: member.process.code, unit_price: member.price,
      inspection_after: endsAtMainQC && index === members.length - 1 ? null : member.inspection,
    })),
  }
  const params = { product_code: product }
  if (!original || original.locked) return (await service.post<ProcessSetOption>(path, payload, { params })).data
  return (await service.put<ProcessSetOption>(path + '/' + original.id, {
    ...payload, expected_version: original.set_version,
    expected_members: original.members.map(({ process_code, unit_price, inspection_after }) =>
      ({ process_code, unit_price, inspection_after })),
  }, { params })).data
}
