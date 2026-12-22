import { DEPARTMENT_REPORT_PREFIXES } from '@/permission/constants'

export const departmentReports = {
  issues: { title: '出料明细', permission: DEPARTMENT_REPORT_PREFIXES.issues },
  assignments: { title: '派工明细', permission: DEPARTMENT_REPORT_PREFIXES.assignments },
  quality: { title: '质检明细', permission: DEPARTMENT_REPORT_PREFIXES.quality },
  grinding_workers: { title: '表面处理工人统计', permission: DEPARTMENT_REPORT_PREFIXES.grinding_workers },
  qc_workers: { title: '质检工人统计', permission: DEPARTMENT_REPORT_PREFIXES.qc_workers },
}
export type DepartmentReportType = keyof typeof departmentReports

export function departmentReportTypes(code: string) {
  const types: DepartmentReportType[] = ['issues', 'assignments']
  if (code === 'qc') types.push('quality', 'qc_workers')
  if (code === 'polishing') types.push('grinding_workers')
  return types
}
