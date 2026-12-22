"""Department permission catalog and account defaults."""

from domain import permissions as p

PRODUCTION = frozenset(p.DEPARTMENT_NAMES.keys() - p.MANAGEMENT_ROLES.keys())
CATALOG_DEPARTMENTS = PRODUCTION - {'warehouse'}
ROUTE_DEPARTMENTS = {'stamp', 'machining', 'polishing', 'assembly'}
REPORTING = PRODUCTION - {'warehouse', 'outsource'}

PROCESSING = PRODUCTION - {'warehouse', 'qc'}

GROUPS = (
    ('生产查询', PRODUCTION, {
        p.DEPARTMENT_WORK_ORDER_VIEW: '查看工序任务', p.MATERIAL_VIEW: '查看工序内物料',
        p.STOCK_VIEW: '查看库存',
    }),
    ('生产查询', PROCESSING, {p.DOCUMENT_MATERIAL: '查看在单物料'}),
    ('冲压首工序', {'stamp'}, {
        p.STAMP_INPUT: '投料', p.STAMP_OUTPUT: '出料', p.STAMP_REINSPECT: '直接复检',
    }),
    ('派工与加工', PROCESSING - {'outsource'}, {p.GRIND_ASSIGN: '派工'}),
    ('派工与加工', {'outsource'}, {p.GRIND_ASSIGN: '委外派工'}),
    ('派工与加工', PROCESSING, {
        p.GRIND_RESULT: '录入加工结果', p.GRIND_ISSUE: '过程送检', p.MAIN_INSPECTION: '主流程送检',
    }),
    ('返修', PROCESSING, {
        p.REPAIR_RECEIVE: '接收返修回料', p.REPAIR_ASSIGN: '返修派工',
        p.REPAIR_RESULT: '录入返修结果', p.REPAIR_RETURN: '返修复检',
    }),
    ('质检', {'qc'}, {
        p.QC_HISTORY: '查看质检记录', p.QC_RECEIVE: '接收送检单', p.QC_ASSIGN: '派检',
        p.QC_INSPECT: '录入初检结果', p.QC_REINSPECT: '录入复检结果',
    }),
    ('质检处置', {'qc'}, {
        p.QC_GOOD: '合格回料', p.QC_REPAIR_ORIGINAL: '返修回料', p.QC_IN: '合格入库', p.QC_SCRAP: '报废入库',
    }),
    ('领料', PRODUCTION, {p.REQUEST_VIEW: '查看领料申请'}),
    ('领料', PRODUCTION - {'warehouse'}, {p.REQUEST_CREATE: '申请领料'}),
    ('领料', {'warehouse', 'assembly', 'polishing'}, {p.REQUEST_TICKET: '开领料单'}),
    ('物料交接', PRODUCTION | {'pmc'}, {p.HANDOFF_VIEW: '查看待处理单据', p.HISTORY_VIEW: '查看交接历史'}),
    ('物料交接', PRODUCTION, {p.HANDOFF_SEND: '确认发出', p.HANDOFF_CANCEL: '取消单据'}),
    ('物料交接', PROCESSING, {
        p.HANDOFF_CREATE: '开移料单', p.SCRAP_IN: '开报废入库单', p.TRANSFER_CONFIRM: '接收合格回料',
        p.HANDOFF_RECEIVE: '接收领料单', p.MOVE_RECEIVE: '接收移料单',
    }),
    ('仓库作业', {'warehouse', 'assembly'}, {p.STOCK_RECEIVE: '接收合格入库单'}),
    ('仓库作业', {'warehouse'}, {
        p.SCRAP_RECEIVE: '接收报废入库单', p.PURCHASE_RECEIVE: '外购入库',
        p.WAREHOUSE_MANUAL: '登记入库',
    }),
    ('销售出库', {'warehouse'}, {
        p.SALES_RECORDS: '查看销售出库单', p.WAREHOUSE_SALE_CONFIRM: '确认销售出库',
    }),
    ('工人', CATALOG_DEPARTMENTS - {'outsource'}, {
        p.WORKER_VIEW: '查看工人', p.WORKER_ADD: '新增工人', p.GRIND_WORKER_MANAGE: '编辑工人',
    }),
    ('加工商', {'outsource'}, {
        p.WORKER_VIEW: '查看加工商', p.WORKER_ADD: '新增加工商', p.GRIND_WORKER_MANAGE: '编辑加工商',
    }),
    ('工艺', CATALOG_DEPARTMENTS, {
        p.PROCESS_VIEW: '查看工艺', p.PROCESS_ADD: '新增工艺', p.GRIND_PROCESS_MANAGE: '编辑工艺',
    }),
    ('工艺路线', ROUTE_DEPARTMENTS, {
        p.ROUTE_VIEW: '查看路线', p.ROUTE_CREATE: '新建路线', p.ROUTE_CONFIGURE: '配置任务路线',
    }),
    ('客户订单', {'business', 'pmc'}, {'order:view': '查看客户订单'}),
    ('客户订单', {'business'}, {
        'order:add': '录入订单', p.ORDER_EDIT: '编辑订单', p.ORDER_PUBLISH: '发布订单',
        p.ORDER_CANCEL: '取消订单', p.ORDER_CLOSE: '结单',
    }),
    ('销售出库', {'business'}, {
        p.SALES_STOCK: '查看成品库存', 'sales:view': '查看出库记录', 'sales:add': '创建销售出库单',
        p.DOCUMENT_PRINT: '打印销售出库单',
    }),
    ('生产计划', {'pmc'}, {
        p.PLAN_VIEW: '查看计划', p.PLAN_ADD: '创建计划', p.PLAN_EDIT: '编辑计划',
        p.PLAN_CONFIRM: '发布计划', p.PLAN_UNCONFIRM: '撤回发布',
        p.PLAN_FREEZE: '冻结明细', p.PLAN_UNFREEZE: '解冻明细',
        p.PLAN_COMPLETE: '完成计划', p.PLAN_CANCEL: '取消计划',
    }),
    ('备料计划', {'pmc'}, {
        p.PREPARATION_VIEW: '查看计划', p.PREPARATION_ADD: '创建计划', p.PREPARATION_EDIT: '编辑计划',
        p.PREPARATION_CONFIRM: '发布计划', p.PREPARATION_UNCONFIRM: '撤回发布',
        p.PREPARATION_COMPLETE: '完成计划', p.PREPARATION_CANCEL: '取消计划',
    }),
    ('生产进度', {'pmc'}, {
        p.PLAN_PROGRESS: '查看生产进度', p.PREPARATION_PROGRESS: '查看备料进度', p.ORDER_PROGRESS: '查看订单进度',
        p.TASK_VIEW: '查看工序任务', p.PLAN_SCHEDULE: '排产', p.QC_HISTORY: '查看质检记录',
    }),
    ('物料', {'pmc'}, {
        p.MATERIAL_VIEW: '查看工序内物料', p.DOCUMENT_MATERIAL: '查看在单物料', p.STOCK_VIEW: '查看库存',
        p.SALES_RECORDS: '查看销售出库记录', p.STOCK_SUMMARY: '查看全厂总量',
    }),
    ('工程产品', {'engineering'}, {
        p.PRODUCT_VIEW: '查看工程资料', p.PRODUCT_ADD: '创建产品', p.PRODUCT_EDIT: '编辑产品资料',
        p.CUSTOMER_ADD: '新增客户', p.PRODUCT_CODES: '维护客编',
    }),
    ('版本与流程图', {'engineering'}, {
        p.PRODUCT_VERSION: '创建版本', p.PRODUCT_EDITION: '创建版号',
        p.PRODUCT_FLOW_EDIT: '编辑流程图', p.PRODUCT_VERSION_PUBLISH: '发布版号',
        p.PRODUCT_ROUTE_CREATE: '新建工艺路线',
    }),
    ('BOM', {'engineering'}, {p.PRODUCT_BOM: '编辑配件 BOM', p.PRODUCT_ASSEMBLY_BOM: '编辑装配体 BOM'}),
    ('操作流水', PRODUCTION | {'pmc'}, {p.LEDGER_VIEW: '查看操作流水'}),
    ('操作流水', {'business'}, {p.SALES_LEDGER: '查看销售流水'}),
    ('操作流水', PRODUCTION | {'business'}, {p.LEDGER_REVERSE: '撤回操作'}),
    ('单据打印', PRODUCTION | {'pmc'}, {p.DOCUMENT_PRINT: '打印单据'}),
    ('生产报表', {'pmc'}, {p.PLAN_REPORT_VIEW: '查看计划报表', p.PLAN_REPORT: '导出计划报表'}),
    ('生产报表', REPORTING, {p.REPORT_VIEW: '查看出料明细', p.REPORT_EXPORT: '导出出料明细'}),
    ('生产报表', REPORTING, {
        p.REPORT_PERMISSIONS['assignments'][0]: '查看派工明细', p.REPORT_PERMISSIONS['assignments'][1]: '导出派工明细',
    }),
    ('生产报表', {'qc'}, {
        p.REPORT_PERMISSIONS['quality'][0]: '查看质检明细', p.REPORT_PERMISSIONS['quality'][1]: '导出质检明细',
    }),
    ('生产报表', {'polishing'}, {
        p.REPORT_PERMISSIONS['grinding_workers'][0]: '查看工人统计',
        p.REPORT_PERMISSIONS['grinding_workers'][1]: '导出工人统计',
    }),
    ('生产报表', {'qc'}, {
        p.REPORT_PERMISSIONS['qc_workers'][0]: '查看质检工人统计', p.REPORT_PERMISSIONS['qc_workers'][1]: '导出质检工人统计',
    }),
)

CATALOG_WRITES = {p.GRIND_WORKER_MANAGE, p.GRIND_PROCESS_MANAGE, p.WORKER_ADD, p.PROCESS_ADD, p.ROUTE_CREATE}
SUPERVISOR_DEFAULTS = CATALOG_WRITES | {
    p.WAREHOUSE_MANUAL, p.ORDER_CANCEL, p.PREPARATION_CONFIRM, p.PREPARATION_UNCONFIRM,
    p.PREPARATION_CANCEL, p.PREPARATION_COMPLETE,
    p.WAREHOUSE_SALE_CONFIRM, p.ORDER_CLOSE, p.PLAN_CONFIRM, p.PLAN_UNCONFIRM,
    p.PLAN_COMPLETE, p.PLAN_CANCEL, p.PLAN_FREEZE, p.PLAN_UNFREEZE,
    p.PRODUCT_VERSION_PUBLISH,
    *[export for _, export in p.REPORT_PERMISSIONS.values()],
}


def department_permissions(department: str) -> dict[str, dict[str, str]]:
    return {code: {'code': code, 'label': label, 'group': group}
            for group, departments, options in GROUPS if department in departments
            for code, label in options.items()}


def assignable_permissions(department: str, position: str) -> set[str]:
    codes = set(department_permissions(department))
    if position == 'clerk':
        codes.difference_update(CATALOG_WRITES)
    return codes


def defaults(department: str, position: str) -> list[str]:
    return [code for code in department_permissions(department)
            if not (department == 'stamp' and code == p.REPAIR_ASSIGN)
            and not (department == 'warehouse' and position == 'clerk' and code == p.SALES_RECORDS)
            and (position == 'supervisor' or code not in SUPERVISOR_DEFAULTS)]


def account_department(user) -> str | None:
    if user.department_code:
        return user.department_code
    return next((department for department, role in p.MANAGEMENT_ROLES.items() if user.role == role), None)


def account_permissions(user) -> list[str]:
    if user.role == 'system_admin' and user.is_system:
        return [p.ADMIN_ACCOUNTS]
    department = account_department(user)
    if department is None:
        return []
    if user.permissions is None:
        return defaults(department, user.position)
    allowed = assignable_permissions(department, user.position)
    codes = user.permissions.split(',')
    return list(dict.fromkeys(code for code in codes if code in allowed))
