"""Department permission catalog and account defaults."""

from domain import permissions as p

PRODUCTION = frozenset(p.DEPARTMENT_NAMES.keys() - p.MANAGEMENT_ROLES.keys())
REPORTING = PRODUCTION - {'warehouse', 'outsource'}

GROUPS = (
    ('查看生产安排、库存与记录', PRODUCTION, {
        p.DEPARTMENT_WORK_ORDER_VIEW: '查看生产安排', p.MATERIAL_VIEW: '查看工序内物料',
        p.STOCK_VIEW: '查看库存', p.TODO_VIEW: '查看待办', p.LEDGER_VIEW: '查看部门及工单流水',
        p.HANDOFF_VIEW: '查看待处理交接票', p.HISTORY_VIEW: '查看交接票历史', p.REQUEST_VIEW: '查看领料申请',
    }),
    ('查看生产安排、库存与记录', REPORTING, {p.REPORT_VIEW: '查看出料报表'}),
    ('普通出料与交接确认', PRODUCTION - {'warehouse', 'qc'}, {p.HANDOFF_CREATE: '创建普通出料票'}),
    ('普通出料与交接确认', PRODUCTION, {
        p.HANDOFF_CONFIRM: '确认普通出料', p.HANDOFF_CANCEL: '取消待确认票',
    }),
    ('普通到料登记', PRODUCTION - {'stamp', 'qc'}, {p.HANDOFF_RECEIVE: '登记普通到料'}),
    ('仓库领料实收', {'stamp'}, {p.HANDOFF_RECEIVE: '登记仓库领料实收'}),
    ('返修接收与加工结果', PRODUCTION, {
        p.REPAIR_RECEIVE: '接收返修', p.REPAIR_RETURN: '返修整单送检或登记结果',
    }),
    ('领料申请办理', PRODUCTION - {'warehouse'}, {
        p.REQUEST_CREATE: '提交领料申请', p.REQUEST_CANCEL: '取消领料申请',
    }),
    ('工序回料', PRODUCTION - {'warehouse', 'qc'}, {p.TRANSFER_CONFIRM: '接收品质放行料'}),
    ('撤回已办操作', PRODUCTION - {'warehouse'}, {p.REVOKE_PERMISSIONS['issue']: '撤回出料'}),
    ('撤回已办操作', PRODUCTION - {'stamp', 'qc'}, {p.REVOKE_PERMISSIONS['receipt']: '撤回到料'}),
    ('撤回已办操作', {'stamp'}, {p.REVOKE_PERMISSIONS['receipt']: '撤回工序回料'}),
    ('撤回已办操作', PRODUCTION, {p.REVOKE_PERMISSIONS['rework']: '撤回返修操作'}),
    ('单据打印与报表', PRODUCTION, {p.DOCUMENT_PRINT: '打印或重打单据'}),
    ('单据打印与报表', REPORTING, {p.REPORT_EXPORT: '导出出料报表'}),
    ('车间派工', {'stamp', 'machining', 'polishing', 'assembly', 'outsource', 'purchase'}, {
        p.GRIND_ASSIGN: '创建生产派工或返修单', p.GRIND_ISSUE: '登记加工结果或整单送检',
    }),
    ('磨房计件', {'polishing'}, {p.GRIND_STATS: '查看工人计件及质检'}),
    ('工人和工艺档案', {'stamp', 'machining', 'polishing', 'assembly', 'outsource', 'purchase', 'qc'}, {
        p.GRIND_WORKER_MANAGE: '维护车间工人', p.GRIND_PROCESS_MANAGE: '维护车间工艺',
    }),
    ('撤回已办操作', {'stamp', 'machining', 'polishing', 'assembly'}, {p.REVOKE_PERMISSIONS['assignment']: '撤回派工和加工回交'}),
    ('单据打印与报表', {'polishing'}, {
        p.REPORT_PERMISSIONS['grinding_workers'][0]: '查看磨房工人质检表',
        p.REPORT_PERMISSIONS['grinding_workers'][1]: '导出磨房工人质检表',
    }),
    ('质检来料、派工与结果', {'qc'}, {
        p.QC_RECEIVE: '接收整单送检', p.QC_ASSIGN: '整单派给质检工人', p.QC_INSPECT: '登记本人初检结果',
        p.QC_REINSPECT: '登记本人复检结果', p.QC_HISTORY: '查看质检记录', p.QC_WORKER_STATS: '查看质检工人工作情况',
    }),
    ('质检返修处理', {'qc'}, {
        p.QC_REPAIR_ORIGINAL: '发起原部门返修',
    }),
    ('合格料与报废料出料', {'qc'}, {
        p.QC_GOOD: '创建合格料出料票', p.QC_SCRAP: '创建单笔报废出料票', p.QC_SCRAP_BATCH: '创建批量报废出料票',
        p.QC_SCRAP_CONFIRM: '确认报废出料',
    }),
    ('撤回已办操作', {'qc'}, {
        p.REVOKE_PERMISSIONS['qc_receipt']: '撤回质检到料',
        p.REVOKE_PERMISSIONS['inspection']: '撤回质检结果及处置',
    }),
    ('单据打印与报表', {'qc'}, {
        p.REPORT_PERMISSIONS['qc_workers'][0]: '查看 QC 工人工作表', p.REPORT_PERMISSIONS['qc_workers'][1]: '导出 QC 工人工作表',
    }),
    ('领料申请办理', {'warehouse', 'assembly', 'polishing'}, {
        p.REQUEST_REJECT: '驳回领料申请', p.REQUEST_TICKET: '按申请生成领料交接票',
    }),
    ('仓库出料与入库登记', {'warehouse'}, {
        p.WAREHOUSE_TRANSFER_RECEIVE: '登记冻结或完成转仓入库', p.WAREHOUSE_FINISHED_RECEIVE: '登记成品入库',
        p.WAREHOUSE_MANUAL: '无来源入库',
    }),
    ('销售出库交接', {'warehouse'}, {
        p.WAREHOUSE_SALE_CONFIRM: '确认销售出库', p.WAREHOUSE_SALE_CANCEL: '取消销售待发或撤回误确认',
    }),
    ('撤回已办操作', {'warehouse'}, {
        p.REVOKE_PERMISSIONS['warehouse']: '撤回仓库出料', p.REVOKE_PERMISSIONS['manual_stock']: '撤回无来源入库',
    }),
    ('客户订单查询', {'business'}, {'order:view': '查看客户订单'}),
    ('客户订单录入与结单', {'business'}, {'order:add': '创建客户订单', p.ORDER_CLOSE: '客户订单结单'}),
    ('销售库存与出库记录', {'business'}, {'sales:view': '查看可售库存和销售出库记录'}),
    ('销售出库开票及打印', {'business'}, {
        'sales:add': '创建销售出库交接票', p.DOCUMENT_PRINT: '打印销售出库单',
    }),
    ('订单、生产与物料查询', {'pmc'}, {
        'order:view': '查看客户订单',
        p.PLAN_VIEW: '查看生产及备料计划', p.PLAN_PROGRESS: '查看生产进度', p.QC_HISTORY: '查看质检记录',
        p.STOCK_VIEW: '查看仓库库存',
        p.HISTORY_VIEW: '查看交接票历史', p.LEDGER_VIEW: '查看生产流水',
    }),
    ('计划编制与排产', {'pmc'}, {
        p.PLAN_ADD: '创建生产计划', p.PLAN_EDIT: '编辑生产计划', p.PREPARATION_ADD: '创建备料计划',
        p.PREPARATION_EDIT: '编辑备料计划', p.PLAN_SCHEDULE: '排产',
    }),
    ('计划状态管理', {'pmc'}, {
        p.PLAN_CONFIRM: '发布计划', p.PLAN_UNCONFIRM: '撤回发布计划',
        p.PLAN_FREEZE: '冻结计划产品', p.PLAN_UNFREEZE: '解冻计划产品',
        p.PLAN_COMPLETE: '完成计划',
        p.PLAN_CANCEL: '取消计划',
    }),
    ('单据打印与报表', {'pmc'}, {p.DOCUMENT_PRINT: '打印单据', p.PLAN_REPORT: '导出报表'}),
    ('产品基础资料', {'engineering'}, {
        p.PRODUCT_VIEW: '查看产品及版本', p.PRODUCT_ADD: '创建产品', p.PRODUCT_EDIT: '编辑产品基础资料',
    }),
    ('版本设计与流程图', {'engineering'}, {
        p.PRODUCT_VERSION: '创建产品版本', p.PRODUCT_BOM: '编辑配件 BOM',
        p.PRODUCT_ASSEMBLY_BOM: '编辑装配体 BOM', p.PRODUCT_FLOW_EDIT: '编辑流程图',
    }),
    ('发布版号', {'engineering'}, {p.PRODUCT_VERSION_PUBLISH: '发布版号'}),
)

# Basic categories combine permissions from different advanced groups into a job.
BASIC_GROUPS = (
    ('查阅生产记录和库存', PRODUCTION, (
        p.DEPARTMENT_WORK_ORDER_VIEW, p.MATERIAL_VIEW, p.TODO_VIEW, p.LEDGER_VIEW, p.STOCK_VIEW,
        p.HANDOFF_VIEW, p.HISTORY_VIEW, p.GRIND_STATS, p.QC_HISTORY, p.QC_WORKER_STATS,
    )),
    ('办理出料及工序回料', {'stamp'}, (
        p.HANDOFF_CREATE, p.HANDOFF_CONFIRM, p.HANDOFF_CANCEL, p.TRANSFER_CONFIRM,
    )),
    ('登记仓库领料实收', {'stamp'}, (p.HANDOFF_RECEIVE,)),
    ('办理到料、出料及工序回料', PRODUCTION - {'stamp', 'qc', 'warehouse'}, (
        p.HANDOFF_CREATE, p.HANDOFF_CONFIRM, p.HANDOFF_CANCEL, p.HANDOFF_RECEIVE,
        p.TRANSFER_CONFIRM,
    )),
    ('登记送检来料、整单派检及放行合格料', {'qc'}, (
        p.QC_RECEIVE, p.QC_ASSIGN, p.QC_GOOD, p.HANDOFF_CONFIRM, p.HANDOFF_CANCEL,
    )),
    ('登记入库与办理库存出料', {'warehouse'}, (
        p.HANDOFF_RECEIVE, p.WAREHOUSE_TRANSFER_RECEIVE, p.WAREHOUSE_FINISHED_RECEIVE,
        p.HANDOFF_CONFIRM, p.HANDOFF_CANCEL,
    )),
    ('提交与跟踪领料申请', PRODUCTION - {'warehouse'}, (p.REQUEST_VIEW, p.REQUEST_CREATE, p.REQUEST_CANCEL)),
    ('按负责仓位办理领料申请并开票', {'warehouse', 'assembly', 'polishing'}, (p.REQUEST_VIEW, p.REQUEST_TICKET)),
    ('办理返修接收和回交', PRODUCTION - {'qc'}, (p.REPAIR_RECEIVE, p.REPAIR_RETURN)),
    ('发起返修与办理返修交接', {'qc'}, (
        p.QC_REPAIR_ORIGINAL, p.REPAIR_RECEIVE, p.REPAIR_RETURN,
    )),
    ('车间派工、回交与送检', {'stamp', 'machining', 'polishing', 'assembly'}, (p.GRIND_ASSIGN, p.GRIND_ISSUE)),
    ('登记质检结果', {'qc'}, (p.QC_INSPECT, p.QC_REINSPECT)),
    ('办理报废料出料', {'qc'}, (p.QC_SCRAP, p.QC_SCRAP_BATCH, p.QC_SCRAP_CONFIRM)),
    ('无来源入库', {'warehouse'}, (p.WAREHOUSE_MANUAL,)),
    ('确认或取消销售出库', {'warehouse'}, (p.WAREHOUSE_SALE_CONFIRM, p.WAREHOUSE_SALE_CANCEL)),
    ('维护工人或工艺', {'stamp', 'machining', 'polishing', 'assembly', 'qc'}, (p.GRIND_WORKER_MANAGE, p.GRIND_PROCESS_MANAGE)),
    ('撤回已登记业务', PRODUCTION, tuple(p.REVOKE_PERMISSIONS.values())),
    ('打印单据与查阅、导出报表', PRODUCTION - {'warehouse'}, (
        p.DOCUMENT_PRINT, *(code for report in p.REPORT_PERMISSIONS.values() for code in report),
    )),
    ('打印单据', {'warehouse', 'business'}, (p.DOCUMENT_PRINT,)),
    ('查阅订单和销售出库记录', {'business'}, ('order:view', 'sales:view')),
    ('录入客户订单', {'business'}, ('order:add',)),
    ('客户订单结单', {'business'}, (p.ORDER_CLOSE,)),
    ('创建销售出库单', {'business'}, ('sales:add',)),
    ('查阅订单、生产与物料记录', {'pmc'}, (
        'order:view', p.PLAN_VIEW, p.PLAN_PROGRESS, p.QC_HISTORY, p.STOCK_VIEW,
        p.HISTORY_VIEW, p.LEDGER_VIEW,
    )),
    ('编制计划与排产', {'pmc'}, (
        p.PLAN_ADD, p.PLAN_EDIT, p.PREPARATION_ADD, p.PREPARATION_EDIT, p.PLAN_SCHEDULE,
    )),
    ('发布或撤回计划', {'pmc'}, (p.PLAN_CONFIRM, p.PLAN_UNCONFIRM)),
    ('冻结或解冻产品', {'pmc'}, (p.PLAN_FREEZE, p.PLAN_UNFREEZE)),
    ('完成或取消计划', {'pmc'}, (p.PLAN_COMPLETE, p.PLAN_CANCEL)),
    ('打印单据与导出报表', {'pmc'}, (p.DOCUMENT_PRINT, p.PLAN_REPORT)),
    ('查看工程资料', {'engineering'}, (p.PRODUCT_VIEW,)),
    ('维护产品、BOM 和流程图', {'engineering'}, (
        p.PRODUCT_ADD, p.PRODUCT_EDIT, p.PRODUCT_VERSION, p.PRODUCT_BOM, p.PRODUCT_ASSEMBLY_BOM, p.PRODUCT_FLOW_EDIT,
    )),
    ('发布版号', {'engineering'}, (p.PRODUCT_VERSION_PUBLISH,)),
)

SUPERVISOR_DEFAULTS = frozenset(p.REVOKE_PERMISSIONS.values()) | {
    p.GRIND_WORKER_MANAGE, p.GRIND_PROCESS_MANAGE, p.WAREHOUSE_MANUAL,
    p.WAREHOUSE_SALE_CONFIRM, p.WAREHOUSE_SALE_CANCEL, p.ORDER_CLOSE, p.PLAN_CONFIRM, p.PLAN_UNCONFIRM,
    p.PLAN_COMPLETE, p.PLAN_CANCEL, p.PLAN_FREEZE, p.PLAN_UNFREEZE,
    p.PRODUCT_VERSION_PUBLISH,
    p.QC_SCRAP_BATCH, *[export for _, export in p.REPORT_PERMISSIONS.values()],
}

DEFERRED_ACTIONS = frozenset(p.REVOKE_PERMISSIONS.values()) | {
    p.HANDOFF_CANCEL, p.REQUEST_CANCEL, p.REQUEST_REJECT, p.WAREHOUSE_MANUAL, p.WAREHOUSE_SALE_CANCEL,
}
INSPECTION_RESULTS = frozenset({p.QC_INSPECT, p.QC_REINSPECT})


def department_permissions(department: str, *, position: str = 'clerk') -> dict[str, dict[str, str]]:
    return {code: {'code': code, 'label': label, 'group': group}
            for group, departments, options in GROUPS if department in departments
            for code, label in options.items() if code not in DEFERRED_ACTIONS
            and ((code in INSPECTION_RESULTS) == (position == 'worker'))}


def basic_permission_groups(department: str, catalogue: dict[str, dict[str, str]]) -> list[dict]:
    groups = []
    for label, departments, permissions in BASIC_GROUPS:
        if department not in departments:
            continue
        codes = [code for code in permissions if code in catalogue]
        if codes:
            groups.append({'label': label, 'codes': codes})
    return groups


def defaults(department: str, position: str) -> list[str]:
    return [code for code in department_permissions(department, position=position)
            if position == 'supervisor' or code not in SUPERVISOR_DEFAULTS]


def account_department(user) -> str | None:
    if user.department_code:
        return user.department_code
    return next((department for department, role in p.MANAGEMENT_ROLES.items() if user.role == role), None)


def account_permissions(user) -> list[str]:
    if user.role == 'system_admin' and user.is_system:
        return [p.ADMIN_ACCOUNTS]
    if user.position == 'worker':
        allowed = set(department_permissions(account_department(user), position='worker'))
        return sorted(allowed if user.permissions is None else allowed.intersection(user.permissions.split(',')))
    department = account_department(user)
    if department is None:
        return []
    if user.permissions is None:
        return defaults(department, user.position)
    allowed = department_permissions(department)
    codes = user.permissions.split(',')
    return list(dict.fromkeys(code for code in codes if code in allowed and code not in INSPECTION_RESULTS))
