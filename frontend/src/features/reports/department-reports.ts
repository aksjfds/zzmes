import { DEPARTMENT_REPORT_PREFIXES } from '@/app/permission/constants'

export const titles = {
  orders_progress: '客户订单进度表', production: '生产计划进度表', stocking: '备料计划进度表', department: '部门生产进度表',
  orders: '客户订单表',
  shipments: '销售出库表',
  issues: '出料表',
  assignments: '派工表',
  piecework: '计件表',
  hourly: '计时表',
  repairs: '返修表',
  components: '配件消耗表',
  outsourcing: '委外表',
  settlement: '委外结算表',
  quality: '质检表',
  qc_workers: '派检表',
  inventory: '库存收发表',
  inbound: '入库表',
  warehouse_issues: '发料表',
  purchases: '外购入库表',
} as const
export type DepartmentReportType = keyof typeof titles
export const reportTypes: Record<string, DepartmentReportType[]> = {
  business: ['orders', 'shipments'],
  pmc: ['orders_progress', 'production', 'stocking', 'department'],
  stamp: ['issues', 'assignments', 'piecework', 'hourly'],
  machining: ['assignments', 'piecework', 'hourly', 'repairs'],
  polishing: ['assignments', 'piecework', 'hourly', 'repairs'],
  assembly: ['assignments', 'piecework', 'hourly', 'repairs', 'components'],
  outsource: ['outsourcing', 'settlement', 'repairs'],
  qc: ['quality', 'qc_workers', 'piecework', 'hourly'],
  warehouse: ['inventory', 'inbound', 'warehouse_issues', 'purchases', 'shipments'],
}
export const productionReports = ['stamp', 'machining', 'polishing', 'assembly', 'outsource', 'qc', 'warehouse']
export const payReports = new Set<DepartmentReportType>(['piecework', 'hourly', 'settlement'])
export function reportPermission(kind: DepartmentReportType, action: 'view' | 'export') {
  return kind in DEPARTMENT_REPORT_PREFIXES
    ? DEPARTMENT_REPORT_PREFIXES[kind as keyof typeof DEPARTMENT_REPORT_PREFIXES] + ':' + action
    : 'plan:report-' + action
}

export const operations: Record<string, string[]> = {
  stamp: ['OP-ST'], machining: ['OP-CNC', 'OP-NC', 'OP-DRILL'], polishing: ['OP-GRINDING', 'OP-VIBRATION'],
  assembly: ['OP-ASSEMBLY', 'OP-LASER'], outsource: ['OP-OUTSOURCE'], purchase: ['OP-BUY'],
  qc: ['OP-QC-IQC', 'OP-QC-IPQC', 'OP-QC-FQC', 'OP-QC-OQC', 'OP-QC-LINE'],
  warehouse: ['OP-WAREHOUSE', 'OP-FINISHED'],
}
