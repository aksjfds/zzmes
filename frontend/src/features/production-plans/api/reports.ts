import axios from 'axios'
import { service } from '@/api/request'
import type { DepartmentReportType } from './department-reports'

export type ReportPlan = { kind: 'production' | 'stocking'; plan_no: string }
export type ProductionScope = {
  report_type: 'summary' | 'department'
  department_code?: string
  delivery_from?: string
  delivery_to?: string
  product: string
}
export type ProductionReportFilters = ProductionScope & { plans: ReportPlan[] }
export type DepartmentReportFilters = {
  report_type: DepartmentReportType
  plans: ReportPlan[]
  product: string
  date_from?: string
  date_to?: string
  worker?: string
  process?: string
}
export type ReportPage = {
  title: string
  columns: { key: string; label: string; numeric: boolean }[]
  data: Record<string, string | number | boolean | null>[]
  next_cursor: string | null
  total: number | null
}

export async function queryReportPlanChoices(scope: ProductionScope, plan_no: string, cursor: string | null, signal: AbortSignal) {
  return (await service.get<{ data: ReportPlan[]; next_cursor: string | null }>('/production-plans/reports/plan-choices', {
    params: { ...scope, plan_no, cursor }, signal, dialogLookup: true,
  })).data
}

export type ReportRequest =
  | { department?: never; filters: ProductionReportFilters }
  | { department: string; filters: DepartmentReportFilters }

export async function queryReport(request: ReportRequest, cursor: string | null, signal: AbortSignal, dialogLookup = false) {
  const path = request.department
    ? `/departments/${encodeURIComponent(request.department)}/reports/query`
    : '/production-plans/reports/query'
  return (await service.post<ReportPage>(path, { ...request.filters, cursor, limit: 50, include_total: false }, { signal, readOnly: true, dialogLookup })).data
}

export async function exportReport(request: ReportRequest, signal: AbortSignal) {
  const path = request.department
    ? `/departments/${encodeURIComponent(request.department)}/reports.xlsx`
    : '/production-plans/reports/production.xlsx'
  try {
    const response = await service.post<Blob>(path, request.filters, { responseType: 'blob', signal, readOnly: true, timeout: 120000 })
    if (!response.data.size || !String(response.headers['content-type']).includes('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')) {
      throw new Error('报表文件无效，请重新导出')
    }
    return response.data
  } catch (cause) {
    if (axios.isAxiosError(cause) && cause.response?.data instanceof Blob) {
      const text = await cause.response.data.text()
      try { cause.response.data = JSON.parse(text) }
      catch { throw new Error('报表导出失败，请稍后重试') }
    }
    throw cause
  }
}
