import { service } from '@/shared/api/request'

export const departmentNames: Record<string, string> = { stamp: '冲压部', machining: '机加部', polishing: '表面处理部', assembly: '组装部',
  qc: '品质部', outsource: '委外部', purchase: '外购部', warehouse: '仓库部' }

export type ProductionDepartment = { code: string; name: string }
export type ProductionOperation = { code: string; name: string; department_code: string }

export type ProductionWorkshop = { code: string; name: string; department_code: string; group_code: string | null }

export async function queryTaskProducts(department: string, keyword: string) {
  const path = `/departments/${encodeURIComponent(department)}/work-orders`
  const { data } = await service.get<{ data: { product_code: string; product_name: string }[] }>(path, {
    dialogLookup: true, params: { keyword, limit: 50 },
  })
  return [...new Map(data.data.map(row => [row.product_code, row.product_name])).entries()]
    .map(([value, name]) => ({ value, name }))
}

export async function queryProductionWorkshops() {
  return (await service.get<{ data: ProductionWorkshop[] }>('/production-departments/workshops')).data.data
}

export async function queryProductionDepartments() {
  const response = await service.get<ProductionDepartment[]>('/production-departments')
  return response.data
}

export async function queryProcessNodes() {
  const response = await service.get<ProductionOperation[]>('/production-departments/process-nodes')
  return response.data
}
