export const PRODUCT_PERMISSIONS = {
  view: 'engineering:product:view',
  add: 'engineering:product:add',
  edit: 'engineering:product:edit',
  version: 'engineering:product:version',
  versionPublish: 'engineering:product:version-publish',
  bom: 'engineering:product:bom',
  assemblyBom: 'engineering:product:assembly-bom',
  flowEdit: 'engineering:product:flow-edit',
} as const

export const ADMIN_ACCOUNTS = 'admin:accounts:manage'

export const DEPARTMENT_WORK_ORDER_VIEW = 'department:work-order:view'
export const HANDOFF_READ_PERMISSIONS = ['handoff:view', 'handoff:history']
export const HANDOFF_LIST_PERMISSIONS = [
  ...HANDOFF_READ_PERMISSIONS, 'handoff:receive', 'material-request:ticket', 'handoff:create', 'qc:good-issue', 'qc:scrap-issue',
]
export const WORKSHOP_CATALOG_VIEW = 'workshop:catalog:view'
export const WORKSHOP_CATALOG_MANAGE = ['grinding:workers:manage', 'grinding:processes:manage']
export const WORKSHOP_CATALOG_PERMISSIONS = [WORKSHOP_CATALOG_VIEW, ...WORKSHOP_CATALOG_MANAGE]
export const DEPARTMENT_WORKSPACE_PERMISSIONS = [
  DEPARTMENT_WORK_ORDER_VIEW, ...HANDOFF_READ_PERMISSIONS, 'handoff:receive', 'material:view', 'todo:view', 'material-request:view',
  'stock:view', 'warehouse:sales-confirm', 'ledger:view', 'material-request:ticket', 'qc:history', 'qc:good-issue', 'qc:scrap-issue', 'qc:repair-original',
  'qc:inspect', 'qc:reinspect', 'qc:receive', 'qc:assign', 'grinding:assign', 'grinding:assignment-issue', 'repair:return', 'handoff:create', 'transfer:confirm', 'repair:receive',
]
export const PROGRESS_VIEW_PERMISSIONS = ['plan:progress', 'handoff:history', 'qc:history', 'stock:view', 'ledger:view', 'plan:report-export', 'plan:view']
export const DEPARTMENT_REPORT_PREFIXES = {
  issues: 'department-report',
  grinding_workers: 'grinding:report',
  qc_workers: 'qc:report',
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
  report: 'plan:report-export',
  preparationAdd: 'preparation:add',
  preparationEdit: 'preparation:edit',
} as const
