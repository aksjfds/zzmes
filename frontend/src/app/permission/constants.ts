export const PRODUCT_PERMISSIONS = {
  view: 'engineering:product:view',
  add: 'engineering:product:add',
  edit: 'engineering:product:edit',
  finishing: 'engineering:product:version',
  version: 'engineering:product:edition',
  codes: 'engineering:product:codes',
  customerAdd: 'customer:add',
  versionPublish: 'engineering:product:version-publish',
  bom: 'engineering:product:bom',
  assemblyBom: 'engineering:product:assembly-bom',
  flowEdit: 'engineering:product:flow-edit',
} as const

export const ADMIN_ACCOUNTS = 'admin:accounts:manage'

export const DEPARTMENT_WORK_ORDER_VIEW = 'department:work-order:view'
export const HANDOFF_READ_PERMISSIONS = ['handoff:view', 'handoff:history']
export const HANDOFF_LIST_PERMISSIONS = [
  ...HANDOFF_READ_PERMISSIONS, 'handoff:receive', 'handoff:move-receive', 'handoff:stock-receive', 'handoff:scrap-receive',
  'material-request:ticket', 'handoff:create', 'handoff:scrap-in', 'qc:good-in', 'qc:scrap-issue',
]
export const QC_HANDOFF_ACTIONS = [
  'qc:receive', 'material:freeze-transfer', 'grinding:assignment-issue', 'grinding:main-inspection', 'stamp:output', 'stamp:reinspect',
  'repair:return', 'return:receive', 'qc:history', 'return:create',
]
export const PROCESS_ROUTE = {
  view: 'process-route:view',
  create: 'process-route:create',
  configure: 'process-route:configure',
} as const
export const WORKSHOP_CATALOG_PERMISSIONS = [
  'grinding:workers:view', 'grinding:workers:add', 'grinding:processes:view', 'grinding:processes:add',
  PROCESS_ROUTE.view, PROCESS_ROUTE.create,
]
export const SALES_WORKSPACE_PERMISSIONS = ['order:view', 'sales:view', 'sales:stock', 'sales:ledger']
export const PMC_MATERIAL_PERMISSIONS = ['material:view', 'material:document', 'stock:view', 'stock:summary', 'sales:records']
export const DISPATCH_ACTIONS = [
  'repair:assign', 'repair:return', 'repair:result', 'stamp:reinspect',
  'grinding:assignment-issue', 'grinding:result', 'grinding:main-inspection',
]
export const DEPARTMENT_WORKSPACE_PERMISSIONS = [
  DEPARTMENT_WORK_ORDER_VIEW, ...HANDOFF_LIST_PERMISSIONS, 'material:view', 'material:freeze-transfer', 'material:document', 'material-request:view', 'material-request:create',
  'warehouse:manual-stock', 'warehouse:purchase-receive',
  'stock:view', 'sales:records', 'ledger:view', 'qc:history', 'return:create',
  'qc:inspect', 'qc:reinspect', 'qc:receive', 'qc:assign', 'grinding:assign', ...DISPATCH_ACTIONS, 'stamp:output', 'return:receive',
]
export const PROGRESS_VIEW_PERMISSIONS = ['plan:progress', 'preparation:progress', 'order:progress', 'plan:tasks', ...HANDOFF_READ_PERMISSIONS, ...PMC_MATERIAL_PERMISSIONS, 'ledger:view', 'plan:report-view', 'plan:report-export']
export const DEPARTMENT_REPORT_PREFIXES = {
  orders: 'report:orders',
  shipments: 'report:shipments',
  issues: 'department-report',
  assignments: 'assignment-report',
  piecework: 'report:piecework',
  hourly: 'report:hourly',
  repairs: 'report:repairs',
  components: 'report:components',
  outsourcing: 'report:outsourcing',
  settlement: 'report:settlement',
  quality: 'quality-report',
  qc_workers: 'qc:report',
  inventory: 'report:inventory',
  inbound: 'report:inbound',
  warehouse_issues: 'report:warehouse-issues',
  purchases: 'report:purchases',
} as const
export const DEPARTMENT_REPORT_PERMISSIONS = Object.values(DEPARTMENT_REPORT_PREFIXES)
  .flatMap(prefix => [`${prefix}:view`, `${prefix}:export`])

export const PLAN_PERMISSIONS = {
  view: 'plan:view',
  add: 'plan:add',
  edit: 'plan:edit',
  confirm: 'plan:confirm',
  cancel: 'plan:cancel',
  progress: 'plan:progress',
  schedule: 'plan:schedule',
  unconfirm: 'plan:unconfirm',
  complete: 'plan:complete',
  freeze: 'plan:freeze',
  unfreeze: 'plan:unfreeze',
  reportView: 'plan:report-view',
  report: 'plan:report-export',
  preparationView: 'preparation:view',
  preparationAdd: 'preparation:add',
  preparationEdit: 'preparation:edit',
} as const

export const PREPARATION_ACTIONS = {
  confirm: 'preparation:confirm',
  unconfirm: 'preparation:unconfirm',
  cancel: 'preparation:cancel',
  complete: 'preparation:complete',
} as const
