from domain.errors import DomainViolation
from domain.production_operations import DEPARTMENT_NAMES as PRODUCTION_DEPARTMENT_NAMES

PRODUCT_VIEW = "engineering:product:view"
PRODUCT_ADD = "engineering:product:add"
PRODUCT_EDIT = "engineering:product:edit"
PLAN_VIEW = "plan:view"
PLAN_ADD = "plan:add"
PLAN_EDIT = "plan:edit"
PLAN_CONFIRM = "plan:confirm"
PLAN_CANCEL = "plan:cancel"
DEPARTMENT_WORK_ORDER_VIEW = "department:work-order:view"
ADMIN_ACCOUNTS = 'admin:accounts:manage'

HANDOFF_VIEW = 'handoff:view'
HISTORY_VIEW = 'handoff:history'
HANDOFF_CREATE = 'handoff:create'
HANDOFF_CONFIRM = 'handoff:confirm'
HANDOFF_CANCEL = 'handoff:cancel'
HANDOFF_RECEIVE = 'handoff:receive'
DOCUMENT_PRINT = 'document:print'
LEDGER_VIEW = 'ledger:view'
MATERIAL_VIEW = 'material:view'
STOCK_VIEW = 'stock:view'
TODO_VIEW = 'todo:view'
REQUEST_VIEW = 'material-request:view'
REQUEST_CREATE = 'material-request:create'
REQUEST_CANCEL = 'material-request:cancel'
REQUEST_REJECT = 'material-request:reject'
REQUEST_TICKET = 'material-request:ticket'
TRANSFER_CONFIRM = 'transfer:confirm'
REPAIR_RECEIVE = 'repair:receive'
REPAIR_RETURN = 'repair:return'
REPORT_VIEW = 'department-report:view'
REPORT_EXPORT = 'department-report:export'

QC_ASSIGN = 'qc:assign'
QC_RECEIVE = 'qc:receive'
QC_INSPECT = 'qc:inspect'
QC_REINSPECT = 'qc:reinspect'
QC_REPAIR_ORIGINAL = 'qc:repair-original'
QC_GOOD = 'qc:good-issue'
QC_SCRAP = 'qc:scrap-issue'
QC_SCRAP_BATCH = 'qc:scrap-batch'
QC_SCRAP_CONFIRM = 'qc:scrap-confirm'
QC_HISTORY = 'qc:history'
QC_WORKER_STATS = 'qc:workers:statistics'

STAMP_INPUT = 'stamp:input'
GRIND_ASSIGN = 'grinding:assign'
GRIND_ISSUE = 'grinding:assignment-issue'
GRIND_STATS = 'grinding:statistics'
WORKSHOP_CATALOG_VIEW = 'workshop:catalog:view'
GRIND_WORKER_MANAGE = 'grinding:workers:manage'
GRIND_PROCESS_MANAGE = 'grinding:processes:manage'

WAREHOUSE_TRANSFER_RECEIVE = 'warehouse:transfer-receive'
WAREHOUSE_FINISHED_RECEIVE = 'warehouse:finished-receive'
WAREHOUSE_MANUAL = 'warehouse:manual-stock'
WAREHOUSE_SALE_CONFIRM = 'warehouse:sales-confirm'
WAREHOUSE_SALE_CANCEL = 'warehouse:sales-cancel'

ORDER_CLOSE = 'order:close'
PLAN_PROGRESS = 'plan:progress'
PLAN_SCHEDULE = 'plan:schedule'
PLAN_UNCONFIRM = 'plan:unconfirm'
PLAN_COMPLETE = 'plan:complete'
PLAN_FREEZE = 'plan:freeze'
PLAN_UNFREEZE = 'plan:unfreeze'
PLAN_REPORT = 'plan:report-export'
PREPARATION_ADD = 'preparation:add'
PREPARATION_EDIT = 'preparation:edit'
PRODUCT_VERSION = 'engineering:product:version'
PRODUCT_VERSION_PUBLISH = 'engineering:product:version-publish'
PRODUCT_BOM = 'engineering:product:bom'
PRODUCT_ASSEMBLY_BOM = 'engineering:product:assembly-bom'
PRODUCT_FLOW_EDIT = 'engineering:product:flow-edit'

REVOKE_PERMISSIONS = {
    'receipt': 'revoke:receipt', 'issue': 'revoke:issue', 'assignment': 'revoke:grinding-assignment',
    'qc_receipt': 'revoke:qc-receipt', 'inspection': 'revoke:inspection',
    'rework': 'revoke:repair', 'warehouse': 'revoke:warehouse-issue', 'manual_stock': 'revoke:manual-stock',
}

REPORT_PERMISSIONS = {
    'issues': (REPORT_VIEW, REPORT_EXPORT),
    'grinding_workers': ('grinding:report:view', 'grinding:report:export'),
    'qc_workers': ('qc:report:view', 'qc:report:export'),
}

DEPARTMENT_NAMES = {
    'engineering': '工程部', 'business': '业务部', 'pmc': 'PMC', **PRODUCTION_DEPARTMENT_NAMES,
}
MANAGEMENT_ROLES = {'engineering': 'engineer', 'business': 'business', 'pmc': 'planner'}

RESULT_TRANSFER_READ = (HANDOFF_VIEW, TRANSFER_CONFIRM, REPAIR_RECEIVE, QC_HISTORY, QC_GOOD, QC_REPAIR_ORIGINAL)


def require_grant(grants, *required: str) -> None:
    if not any(permission in grants for permission in required):
        raise DomainViolation('permission_denied', '无权办理此操作', status_code=403)
