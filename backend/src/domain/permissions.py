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
HANDOFF_CANCEL_OTHERS = 'handoff:cancel-others'
HANDOFF_CANCEL_INCOMING = 'handoff:cancel-incoming'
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
RETURN_RECEIVE = 'return:receive'
REPAIR_ASSIGN = 'repair:assign'
REPAIR_RETURN = 'repair:return'
REPORT_VIEW = 'department-report:view'
REPORT_EXPORT = 'department-report:export'

QC_ASSIGN = 'qc:assign'
QC_RECEIVE = 'qc:receive'
QC_INSPECT = 'qc:inspect'
QC_REINSPECT = 'qc:reinspect'
RETURN_CREATE = 'return:create'
QC_SCRAP = 'qc:scrap-issue'
QC_HISTORY = 'qc:history'

INSPECTION_READ = (QC_HISTORY, QC_RECEIVE, QC_ASSIGN, QC_INSPECT, QC_REINSPECT, RETURN_CREATE)

STAMP_INPUT = 'stamp:input'
STAMP_OUTPUT = 'stamp:output'
ROUTE_VIEW = 'process-route:view'
ROUTE_CREATE = 'process-route:create'
ROUTE_CONFIGURE = 'process-route:configure'
GRIND_ASSIGN = 'grinding:assign'
GRIND_ISSUE = 'grinding:assignment-issue'
GRIND_WORKER_MANAGE = 'grinding:workers:manage'
GRIND_PROCESS_MANAGE = 'grinding:processes:manage'

WAREHOUSE_TRANSFER = 'warehouse:transfer'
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
PLAN_REPORT_VIEW = 'plan:report-view'
PLAN_REPORT = 'plan:report-export'
PREPARATION_ADD = 'preparation:add'
PREPARATION_EDIT = 'preparation:edit'
PRODUCT_FINISHING = 'engineering:product:version'
PRODUCT_VERSION_PUBLISH = 'engineering:product:version-publish'
PRODUCT_BOM = 'engineering:product:bom'
PRODUCT_ASSEMBLY_BOM = 'engineering:product:assembly-bom'
PRODUCT_FLOW_EDIT = 'engineering:product:flow-edit'

GRIND_RESULT = 'grinding:result'
MAIN_INSPECTION = 'grinding:main-inspection'
FREEZE_TRANSFER = 'material:freeze-transfer'
REPAIR_RESULT = 'repair:result'
STAMP_REINSPECT = 'stamp:reinspect'
DISPATCH_READ = (GRIND_ASSIGN, GRIND_RESULT, GRIND_ISSUE, MAIN_INSPECTION,
                 REPAIR_ASSIGN, REPAIR_RESULT, REPAIR_RETURN, STAMP_REINSPECT)

SCRAP_IN = 'handoff:scrap-in'
QC_IN = 'qc:good-in'
MOVE_RECEIVE = 'handoff:move-receive'
STOCK_RECEIVE = 'handoff:stock-receive'
SCRAP_RECEIVE = 'handoff:scrap-receive'
PURCHASE_RECEIVE = 'warehouse:purchase-receive'
ORDINARY_RECEIVE = {
    'requisition': HANDOFF_RECEIVE, 'operation_transfer': MOVE_RECEIVE,
    'warehouse_in': STOCK_RECEIVE, 'scrap_in': SCRAP_RECEIVE,
}

PRODUCT_ROUTE_CREATE = 'engineering:product:route-create'
PRODUCT_VERSION = 'engineering:product:edition'
PRODUCT_CODES = 'engineering:product:codes'
CUSTOMER_ADD = 'customer:add'
PREPARATION_VIEW = 'preparation:view'
PREPARATION_CONFIRM = 'preparation:confirm'
PREPARATION_UNCONFIRM = 'preparation:unconfirm'
PREPARATION_CANCEL = 'preparation:cancel'
PREPARATION_COMPLETE = 'preparation:complete'
PREPARATION_PROGRESS = 'preparation:progress'
ORDER_PROGRESS = 'order:progress'
TASK_VIEW = 'plan:tasks'
ORDER_EDIT = 'order:edit'
ORDER_PUBLISH = 'order:publish'
ORDER_CANCEL = 'order:cancel'
SALES_STOCK = 'sales:stock'
SALES_RECORDS = 'sales:records'
SALES_LEDGER = 'sales:ledger'
SALES_LEDGER_OTHERS = 'sales:ledger-others'
DOCUMENT_MATERIAL = 'material:document'
STOCK_SUMMARY = 'stock:summary'
WORKER_ADD = 'grinding:workers:add'
PROCESS_ADD = 'grinding:processes:add'
WORKER_VIEW = 'grinding:workers:view'
PROCESS_VIEW = 'grinding:processes:view'
LEDGER_REVERSE = 'ledger:reverse'
LEDGER_REVERSE_OTHERS = 'ledger:reverse-others'


def may_reverse(actor, owner_id):
    permission = LEDGER_REVERSE if owner_id == actor.actor_id else LEDGER_REVERSE_OTHERS
    return permission in actor.permissions

REVOKE_PERMISSIONS = {
    'receipt': 'revoke:receipt', 'issue': 'revoke:issue', 'assignment': 'revoke:grinding-assignment',
    'qc_receipt': 'revoke:qc-receipt', 'inspection': 'revoke:inspection',
    'rework': 'revoke:repair', 'warehouse': 'revoke:warehouse-issue', 'manual_stock': 'revoke:manual-stock',
}

REPORT_CATALOG = {
    'orders': ('客户订单表', {'business'}, 'report:orders'),
    'shipments': ('销售出库表', {'business', 'warehouse'}, 'report:shipments'),
    'issues': ('出料表', {'stamp'}, 'department-report'),
    'assignments': ('派工表', {'stamp', 'machining', 'polishing', 'assembly'}, 'assignment-report'),
    'piecework': ('计件表', {'stamp', 'machining', 'polishing', 'assembly', 'qc'}, 'report:piecework'),
    'hourly': ('计时表', {'stamp', 'machining', 'polishing', 'assembly', 'qc'}, 'report:hourly'),
    'repairs': ('返修表', {'machining', 'polishing', 'assembly', 'outsource'}, 'report:repairs'),
    'components': ('配件消耗表', {'assembly'}, 'report:components'),
    'outsourcing': ('委外表', {'outsource'}, 'report:outsourcing'),
    'settlement': ('委外结算表', {'outsource'}, 'report:settlement'),
    'quality': ('质检表', {'qc'}, 'quality-report'),
    'qc_workers': ('派检表', {'qc'}, 'qc:report'),
    'inventory': ('库存收发表', {'warehouse'}, 'report:inventory'),
    'inbound': ('入库表', {'warehouse'}, 'report:inbound'),
    'warehouse_issues': ('发料表', {'warehouse'}, 'report:warehouse-issues'),
    'purchases': ('外购入库表', {'warehouse'}, 'report:purchases'),
}
REPORT_PERMISSIONS = {
    kind: (prefix + ':view', prefix + ':export')
    for kind, (_, _, prefix) in REPORT_CATALOG.items()
}
PMC_REPORTS = {'orders_progress', 'production', 'stocking', 'department'}
PAY_REPORTS = {'piecework', 'hourly', 'settlement'}

DEPARTMENT_NAMES = {
    'engineering': '工程部', 'business': '业务部', 'pmc': 'PMC', **PRODUCTION_DEPARTMENT_NAMES,
}
MANAGEMENT_ROLES = {'engineering': 'engineer', 'business': 'business', 'pmc': 'planner'}

RESULT_TRANSFER_READ = (HANDOFF_VIEW, RETURN_RECEIVE, QC_HISTORY, RETURN_CREATE)


def require_grant(grants, *required: str) -> None:
    if not any(permission in grants for permission in required):
        raise DomainViolation('permission_denied', '无权办理此操作', status_code=403)


def require_report(actor, department, kind, export):
    if department == "pmc":
        allowed = kind in PMC_REPORTS
    else:
        allowed = kind in REPORT_CATALOG and department in REPORT_CATALOG[kind][1]
    if not allowed:
        raise DomainViolation("report_kind_invalid", "该部门不提供此报表", status_code=422)
    if actor.actor_role == "planner" and department != "business" and kind not in PAY_REPORTS:
        require_grant(actor.permissions, PLAN_REPORT if export else PLAN_REPORT_VIEW)
    elif ((actor.actor_role == "business" and department == "business")
          or (actor.actor_role == "production" and actor.department_code == department and department in PRODUCTION_DEPARTMENT_NAMES)):
        require_grant(actor.permissions, REPORT_PERMISSIONS[kind][int(export)])
    else:
        raise DomainViolation("report_scope_denied", "无权访问该部门报表", status_code=403)
