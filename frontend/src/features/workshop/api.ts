import { service } from '@/shared/api/request'

export type CatalogKind = 'workers' | 'processes'
export type WorkshopRecord = {
  code: string
  name: string
  enabled: boolean
  group_code?: string | null
  workshop_code: string | null
  workshop_name: string | null
  department_code: string
  pay_type?: 'piece' | 'time'
}

export async function queryWorkshopRecords(kind: CatalogKind, page = 1, keyword = '', enabledOnly = false,
  workshopCode?: string, operationNodeCode?: string, code?: string) {
  return (await service.get<{ data: WorkshopRecord[]; total: number }>(`/workshop-catalog/${kind}`, {
    catalogLookup: enabledOnly,
    params: { page, page_size: enabledOnly ? 100 : 20, keyword, enabled_only: enabledOnly,
      workshop_code: workshopCode, operation_node_code: operationNodeCode, code },
  })).data
}

export async function saveWorkshopRecord(kind: CatalogKind, input: Omit<WorkshopRecord, 'workshop_name' | 'department_code'>, editing: boolean) {
  const { code, ...fields } = input
  const path = `/workshop-catalog/${kind}`
  return editing
    ? (await service.put<WorkshopRecord>(`${path}/${encodeURIComponent(code)}`, fields)).data
    : (await service.post<WorkshopRecord>(path, input)).data
}
