"""Department reports use unique dispatch/inspection/handoff facts, not source joins."""

from domain import permissions as p
from domain.production_operations import DEPARTMENT_NAMES
from sqlalchemy import and_, case, func, literal, select

from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.rebuilt_document_feed import document_headers, document_lines
from modules.planning.rebuilt_record_scope import document_scope
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    Stock,
    StockInOperation,
)
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_progress_facts import dispatch_facts
from modules.planning.rebuilt_record_scope import record_visibility
from modules.planning.rebuilt_report_data import (
    QUALITY_COLUMNS,
    Column,
    ReportData,
    fact_dates,
    material_search,
    number,
    plan_scope,
)

IDENTITY = (
    Column("plan_type", "计划类型"), Column("plan_no", "计划号"), Column("order_no", "客户单号"),
    Column("node_code", "节点编码"), Column("product_code", "厂编"), Column("version", "版本"),
    Column("edition", "版号"), Column("item_code", "物料编码"), Column("item_name", "物料名称"),
)


def _authorize(actor, department, kind, export):
    if kind not in {"issues", "assignments", "quality", "grinding_workers", "qc_workers"}:
        raise DomainError("report_kind_invalid", "报表类型无效", status_code=422)
    if department not in DEPARTMENT_NAMES:
        raise DomainError("report_department_invalid", "没有找到所选部门", status_code=404)
    if kind in {"quality", "qc_workers"} and department != "qc" or kind == "grinding_workers" and department != "polishing":
        raise DomainError("report_department_mismatch", "该报表不适用于所选部门", status_code=422)
    if actor.actor_role == "planner":
        p.require_grant(actor.permissions, p.PLAN_REPORT if export else p.PLAN_REPORT_VIEW)
        return
    if actor.actor_role != "production" or actor.department_code != department:
        raise DomainError("report_scope_denied", "只能查看负责部门报表", status_code=403)
    p.require_grant(actor.permissions, p.REPORT_PERMISSIONS[kind][1 if export else 0])


def _identity(task, labels, item=None):
    return [task.c.plan_type, task.c.plan_no, task.c.order_no, task.c.node_code,
            task.c.product_code, task.c.version, task.c.edition,
            (task.c.item_code if item is None else item.label("item_code")), labels.c.item_name]


def _join_task(query, task_id, item_code=None):
    tasks = task_plan_statement(*OperationTask.__table__.c).subquery()
    labels = material_labels_projection()
    query = query.join(tasks, tasks.c.id == task_id).join(labels, and_(
        labels.c.product_code == tasks.c.product_code, labels.c.version == tasks.c.version,
        labels.c.item_code == (item_code if item_code is not None else tasks.c.item_code),
    ))
    return query, tasks, labels


def _apply_filters(query, tasks, labels, filters):
    query = plan_scope(query, tasks.c.plan_type, tasks.c.plan_no, filters.plans)
    return material_search(query, (tasks.c.product_code, labels.c.product_name, labels.c.item_code, labels.c.item_name), filters.product)


def _issue_report(session, actor, department, filters):
    headers, lines = document_headers(), document_lines()
    head, line = headers.c, lines.c
    happened = head.received_at
    task_id = func.coalesce(StockInOperation.task_id, line.target_task_id)
    query = select(head.no.label("no"), line.line_no, line.quantity, line.received_quantity,
                   (line.quantity - line.received_quantity).label("receipt_loss"), head.move_type, head.from_department_code,
                   head.to_department_code, happened.label("confirmed_at"))
    query = query.select_from(lines).join(headers, head.no == line.move_no).outerjoin(
        StockInOperation, StockInOperation.id == line.source_stock_in_operation_id,
    ).join(Stock, Stock.id == line.stock_id)
    query, tasks, labels = _join_task(query, task_id, Stock.item_code)
    query = query.add_columns(*_identity(tasks, labels, Stock.item_code)).where(
        head.from_department_code == department, happened.is_not(None),
        document_scope(session, actor, head, side="sender"),
    )
    # A component remains a component in the report even when its target task produces an assembly.
    query = query.add_columns(Stock.item_code.label("source_item_code"))
    query = _apply_filters(fact_dates(query, happened, filters), tasks, labels, filters)
    columns = (*IDENTITY, Column("no", "业务单号"), number("line_no", "行号"), Column("source_item_code", "来源物料编码"),
               Column("move_type", "单据类型"), Column("from_department_code", "发出部门"),
               Column("to_department_code", "接收部门"), number("quantity", "发出件数"),
               number("received_quantity", "实收件数"), number("receipt_loss", "接收遗失"),
               Column("confirmed_at", "接收时间"))
    return ReportData("出料明细", columns, query, ("no", "line_no"))


def _dispatch_report(session, actor, department, filters):
    facts = dispatch_facts()
    process = staff_labels_projection("processes")
    worker = staff_labels_projection("workers")
    workshop = case((process.c.group_code == "G-ASSEMBLY", worker.c.workshop_code),
                    else_=process.c.workshop_code).label("workshop_code")
    query = select(facts, workshop, process.c.name.label("process_name"), worker.c.name.label("worker_name"))
    query = query.select_from(facts).join(Stock, Stock.id == facts.c.output_stock_id)
    query, tasks, labels = _join_task(query, facts.c.task_id, Stock.item_code)
    query = query.add_columns(*_identity(tasks, labels, Stock.item_code)).join(process, process.c.code == facts.c.process_code).join(
        worker, worker.c.code == facts.c.worker_code,
    ).where(tasks.c.department_code == department,
            record_visibility(session, actor, facts.c.record_kind, facts.c.record_no))
    query = _apply_filters(fact_dates(query, facts.c.created_at, filters), tasks, labels, filters)
    query = material_search(query, (facts.c.worker_code, worker.c.name), filters.worker)
    query = material_search(query, (facts.c.process_code, process.c.name), filters.process)
    columns = (*IDENTITY, Column("record_kind", "执行单类型"), Column("record_no", "执行单号"),
               Column("workshop_code", "工艺车间"), Column("process_code", "工艺编号"), Column("process_name", "工艺名称"),
               Column("worker_code", "工人编号"), Column("worker_name", "工人姓名"),
               number("quantity", "派工数量"), Column("processing_record_no", "加工记录"), Column("inspection_result_no", "结果单"),
               number("actual_work_hours", "实际工时"), *QUALITY_COLUMNS, Column("created_at", "开单时间"))
    if filters.report_type == "assignments":
        return ReportData("派工明细", columns, query, ("record_kind", "record_no"))
    source = query.subquery()
    keys = ("plan_type", "plan_no", "order_no", "node_code", "product_code", "version", "edition", "item_code",
            "item_name", "task_id", "record_kind", "workshop_code", "worker_code", "worker_name", "process_code", "process_name")
    grouped = select(*(getattr(source.c, key) for key in keys), func.count().label("execution_count"),
                     func.sum(source.c.quantity).label("quantity"), func.sum(source.c.actual_work_hours).label("actual_work_hours"),
                     *(func.sum(getattr(source.c, col.key)).label(col.key) for col in QUALITY_COLUMNS)).group_by(
        *(getattr(source.c, key) for key in keys),
    )
    output = (*IDENTITY, Column("record_kind", "执行类别"), Column("workshop_code", "工艺车间"),
              Column("worker_code", "工人编号"), Column("worker_name", "工人姓名"), Column("process_code", "工艺编号"),
              Column("process_name", "工艺名称"), number("execution_count", "执行次数"), number("quantity", "派工数量"),
              number("actual_work_hours", "实际工时"), *QUALITY_COLUMNS)
    return ReportData("表面处理工人统计", output, grouped, ("task_id", "record_kind", "worker_code", "process_code"))


def _quality_report(session, actor, filters):
    facts = dispatch_facts()
    workers = staff_labels_projection("workers")
    processes = staff_labels_projection("processes")
    query = select(facts, workers.c.name.label("inspector_name")).select_from(facts)
    query = query.join(Stock, Stock.id == facts.c.output_stock_id)
    query, tasks, labels = _join_task(query, facts.c.task_id, Stock.item_code)
    query = query.add_columns(*_identity(tasks, labels, Stock.item_code)).outerjoin(
        workers, workers.c.code == facts.c.inspector_worker_code,
    ).outerjoin(processes, processes.c.code == facts.c.process_code).where(
        facts.c.inspection_no.is_not(None),
        record_visibility(session, actor, literal("inspection"), facts.c.inspection_no),
    )
    query = _apply_filters(fact_dates(query, facts.c.inspection_created_at, filters), tasks, labels, filters)
    query = material_search(query, (facts.c.inspector_worker_code, workers.c.name), filters.worker)
    query = material_search(query, (facts.c.process_code, processes.c.name), filters.process)
    query = query.add_columns(
        (facts.c.quantity - facts.c.inspection_received_quantity).label("receipt_loss"),
        case((facts.c.quality_assignment_no.is_not(None), facts.c.inspection_received_quantity), else_=0).label("assigned_quantity"),
        case((facts.c.inspection_result_no.is_not(None), facts.c.inspection_received_quantity), else_=0).label("inspected_quantity"),
    )
    columns = (*IDENTITY, Column("record_kind", "原执行类别"), Column("record_no", "原执行单"),
               Column("inspection_no", "送检单"), Column("quality_assignment_no", "派检单"), Column("qc_task_id", "质检任务编号"),
               Column("qc_node_code", "质检工序编码"), Column("inspection_type", "质检类型"),
               Column("inspection_workshop_code", "检验车间"), Column("inspector_worker_code", "质检工人编号"),
               Column("inspector_name", "姓名"), number("quantity", "送检目标数"),
               number("inspection_received_quantity", "送检实收"), number("receipt_loss", "接收遗失"),
               number("assigned_quantity", "派检数"), number("inspected_quantity", "实检数"), *QUALITY_COLUMNS,
               Column("actual_work_hours", "原实际加工工时"), Column("result_at", "结果时间"))
    if filters.report_type == "quality":
        return ReportData("质检明细", columns, query, ("inspection_no",))
    source = query.where(facts.c.quality_assignment_no.is_not(None)).subquery()
    keys = ("plan_type", "plan_no", "order_no", "node_code", "product_code", "version", "edition", "item_code", "item_name",
            "task_id", "qc_task_id", "inspection_type", "qc_node_code", "record_kind",
            "inspection_workshop_code", "inspector_worker_code", "inspector_name")
    grouped = select(*(getattr(source.c, key) for key in keys), func.count().label("inspection_count"),
                     func.sum(source.c.assigned_quantity).label("assigned_quantity"),
                     func.sum(source.c.inspected_quantity).label("inspected_quantity"),
                     *(func.sum(getattr(source.c, col.key)).label(col.key) for col in QUALITY_COLUMNS)).group_by(
        *(getattr(source.c, key) for key in keys),
    )
    columns = (*IDENTITY, Column("record_kind", "原执行类别"), Column("qc_task_id", "质检任务编号"),
               Column("qc_node_code", "质检工序编码"), Column("inspection_type", "质检类型"),
               Column("inspection_workshop_code", "检验车间"), Column("inspector_worker_code", "质检工人编号"),
               Column("inspector_name", "姓名"), number("inspection_count", "派检次数"),
               number("assigned_quantity", "派检数"), number("inspected_quantity", "实检数"), *QUALITY_COLUMNS)
    return ReportData("质检工人统计", columns, grouped,
                      ("task_id", "qc_task_id", "inspection_type", "record_kind", "inspector_worker_code", "inspection_workshop_code"))


def department_report_dataset(session, actor, department, filters, *, export=False):
    _authorize(actor, department, filters.report_type, export)
    if filters.report_type == "issues":
        if filters.worker or filters.process:
            raise DomainError("issue_report_filter_invalid", "出料明细不支持工人或工艺筛选", status_code=422)
        return _issue_report(session, actor, department, filters)
    if filters.report_type in {"assignments", "grinding_workers"}:
        return _dispatch_report(session, actor, department, filters)
    return _quality_report(session, actor, filters)
