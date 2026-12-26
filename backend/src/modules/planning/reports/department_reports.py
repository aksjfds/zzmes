"""Department reports over active workshop facts, scoped before aggregation."""

from domain import permissions as p
from domain.time import BUSINESS_TIMEZONE
from sqlalchemy import Date, Numeric, and_, case, cast, func, literal, select, union_all

from modules.engineering.node_api import operation_nodes
from modules.engineering.planning_api import material_labels_projection, process_price_projection
from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.execution.persistence import (
    Assignment, AssignmentItem, Inspection, InspectionResult, OperationTask,
    ProcessingRecord, QualityAssignment, Repair, RepairItem,
)
from modules.planning.materials.persistence import Stock, StockInOperation
from modules.planning.ledger.persistence import OperationLedger, OperationReversal
from modules.planning.plans.queries import task_plan_statement
from modules.planning.ledger.record_scope import assignment_visibility, inspection_visibility, task_visibility
from modules.planning.reports.data import Column, ReportData, material_search, number, plan_scope
from modules.planning.execution.stamp_input import stamp_input_lines


DAY = Column("date", "日期")
PLAN = Column("plan_no", "计划号")
FACTORY = Column("factory", "厂编", width=26)
MATERIAL = Column("material", "物料", width=24)
OPERATION = Column("operation_name", "工序")
INSPECTOR = Column("worker_name", "质检员")
INSPECTION = Column("inspection_no", "送检单")
QUALITY = (number("passed", "合格"), number("repair", "返修"), number("scrap", "报废"))
AMOUNT = number("amount", "金额")
HOURS = (number("hours", "工时"), number("hour_price", "时薪"), AMOUNT)


def _day(column):
    return cast(func.timezone(BUSINESS_TIMEZONE.key, column), Date)


def _operation(session, code):
    return case({key: row["name"] for key, row in operation_nodes(session).items()}, value=code)


def _join_task(query, task_id, filters, *, qc=False, item=None):
    tasks = task_plan_statement(*OperationTask.__table__.c).subquery()
    task = tasks.c
    labels = material_labels_projection()
    code = task.item_code if item is None else item
    query = query.join(tasks, task.id == task_id).join(labels, and_(
        labels.c.product_code == task.product_code, labels.c.finishing_code == task.finishing_code,
        labels.c.item_code == code,
    )).add_columns(
        task.plan_no, func.concat(task.product_code, "-", task.finishing_code, task.version, "\n", labels.c.product_name).label("factory"),
        func.concat(code, " · ", labels.c.item_name).label("material"),
    )
    query = plan_scope(query, task.plan_type, task.plan_no, filters.plans)
    if filters.operation_node_code:
        operation = Inspection.qc_node_code if qc else task.operation_node_code
        query = query.where(operation == filters.operation_node_code)
    return query, task


def _stamp(session, actor, filters):
    # One balance per task as of its last active input or direct output.
    lines = stamp_input_lines()
    inputs = select(lines.c.task_id, OperationLedger.operated_at.label("happened"),
                    lines.c.quantity_delta.label("fed"), literal(0).label("direct")).join_from(
        lines, OperationLedger, OperationLedger.no == lines.c.ledger_no,
    ).where(~select(OperationReversal.original_ledger_no).where(
        OperationReversal.original_ledger_no == lines.c.ledger_no).exists())
    outputs = select(Inspection.task_id, Inspection.created_at, literal(0), Inspection.quantity).join_from(
        Inspection, OperationLedger, OperationLedger.no == Inspection.created_ledger_no,
    ).where(OperationLedger.action_kind == "stamp_output")
    events = union_all(inputs, outputs).subquery()
    query = select(events).join(OperationTask, OperationTask.id == events.c.task_id).where(
        OperationTask.department_code == "stamp", task_visibility(session, actor),
    ).subquery()
    totals = select(query.c.task_id, _day(func.max(query.c.happened)).label("date"),
                    func.sum(query.c.fed).label("fed"), func.sum(query.c.direct).label("direct")
                    ).group_by(query.c.task_id).subquery()
    statement, task = _join_task(select(totals), totals.c.task_id, filters)
    statement = statement.add_columns(task.task_quantity, (task.task_quantity - totals.c.fed - totals.c.direct).label("remaining"))
    return ReportData("出料表", (DAY, PLAN, FACTORY, MATERIAL, number("task_quantity", "计划数"),
                      number("fed", "投料"), number("direct", "直接出料"), number("remaining", "剩余")),
                      statement, ("task_id",))


def _results():
    return (InspectionResult.passed_quantity.label("passed"), InspectionResult.repair_quantity.label("repair"),
            InspectionResult.scrap_quantity.label("scrap"))


def _dispatch(session, actor, department, filters):
    kind = filters.report_type
    outsourced = department == "outsource"
    jobs = Repair if kind == "repairs" else Assignment
    workers = staff_labels_projection("workers", include_pay_type=True)
    processes = staff_labels_projection("processes")
    record = ProcessingRecord
    match = record.repair_no == jobs.no if jobs is Repair else and_(
        record.assignment_no == jobs.no, record.repair_no.is_(None))
    query = select(jobs.no.label("record_no"), jobs.quantity, workers.c.name.label("worker_name"),
                   processes.c.name.label("process_name"), *_results()).select_from(jobs).join(
        workers, workers.c.code == jobs.worker_code,
    ).join(processes, processes.c.code == jobs.process_code).outerjoin(record, match).outerjoin(
        InspectionResult, InspectionResult.processing_record_no == record.no,
    ).where(assignment_visibility(session, actor, jobs))
    query, task = _join_task(query, jobs.task_id, filters)
    query = query.where(task.department_code == department).add_columns(
        _operation(session, task.operation_node_code).label("operation_name"))
    query = material_search(query, (jobs.worker_code, workers.c.name), filters.worker)
    query = material_search(query, (jobs.process_code, processes.c.name), filters.process)
    scope = () if department in {"stamp", "outsource"} else (OPERATION,)
    owner = Column("worker_name", "加工商" if outsourced else "工人")
    process = Column("process_name", "工艺")
    key = ("record_no",)
    if kind == "repairs":
        return _repair_report(query, department, scope, owner)
    if kind in {"assignments", "outsourcing"}:
        columns = (DAY, PLAN, FACTORY, MATERIAL, *scope, owner, process,
                   number("quantity", "外发数" if outsourced else "派工数"), *QUALITY)
        return ReportData("委外表" if outsourced else "派工表", columns, query.add_columns(
            _day(jobs.created_at).label("date")), key)
    base = (DAY, *scope, owner, FACTORY, MATERIAL, process)
    if kind == "hourly":
        query = query.where(workers.c.pay_type == "time", record.no.is_not(None)).add_columns(
            _day(record.created_at).label("date"), record.actual_work_hours.label("hours"),
            cast(None, Numeric).label("hour_price"), cast(None, Numeric).label("amount"))
        return ReportData("计时表", (*base, *HOURS), query, key)
    prices = process_price_projection()
    query = query.outerjoin(prices, and_(
        prices.c.process_set_id == Assignment.process_set_id, prices.c.process_code == Assignment.process_code,
    )).where(InspectionResult.no.is_not(None)).add_columns(
        _day(InspectionResult.created_at).label("date"), prices.c.unit_price,
        (prices.c.unit_price * InspectionResult.passed_quantity).label("amount"))
    if not outsourced:
        query = query.where(workers.c.pay_type == "piece")
    return ReportData("委外结算表" if outsourced else "计件表",
                      (*base, number("unit_price", "单价"), number("passed", "计件数"), AMOUNT), query, key)


def _repair_report(query, department, scope, owner):
    original = staff_labels_projection("workers")
    query = query.add_columns(_day(Repair.created_at).label("date"))
    if department == "outsource":
        workers = (owner,)
    else:
        workers = (Column("original_name", "原工人"), Column("worker_name", "返修工人"))
        query = query.outerjoin(Assignment, Assignment.no == Repair.assignment_no).outerjoin(
            original, original.c.code == Assignment.worker_code).add_columns(original.c.name.label("original_name"))
    extra = ()
    if department == "assembly":
        extra = (Column("changed", "更换配件"), number("discarded", "旧件报废"))
        parts = select(RepairItem.repair_no, Stock.item_code, func.sum(RepairItem.quantity).label("qty")).join_from(
            RepairItem, Stock, RepairItem.stock_id == Stock.id).group_by(RepairItem.repair_no, Stock.item_code).subquery()
        changes = select(parts.c.repair_no, func.string_agg(
            func.concat(parts.c.item_code, " × ", parts.c.qty), "、").label("changed"),
            func.sum(parts.c.qty).label("discarded")).group_by(parts.c.repair_no).subquery()
        query = query.outerjoin(changes, changes.c.repair_no == Repair.no).add_columns(
            changes.c.changed, func.coalesce(changes.c.discarded, 0).label("discarded"))
    return ReportData("返修表", (DAY, PLAN, FACTORY, *scope, *workers, number("quantity", "返修"),
                      *extra, number("passed", "复检合格"), number("scrap", "复检报废")), query, ("record_no",))


def _components(session, actor, filters):
    # Split stock sources of the same part must not multiply the assembly quantity.
    def lines(model, item):
        ordinary = model is Assignment
        quantity = item.quantity
        query = select(
            _day(model.created_at).label("date"), model.task_id, Stock.item_code,
            (item.unit_usage if ordinary else literal(None)).label("unit_usage"),
            (quantity if ordinary else literal(0)).label("used"),
            (literal(0) if ordinary else quantity).label("replacement"),
        ).select_from(model).join(item, (item.assignment_no if ordinary else item.repair_no) == model.no).join(
            StockInOperation, StockInOperation.id == item.source_stock_in_operation_id,
        ).join(Stock, Stock.id == StockInOperation.stock_id).where(assignment_visibility(session, actor, model))
        query = query.join(staff, staff.c.code == model.worker_code).join(crafts, crafts.c.code == model.process_code)
        query = material_search(query, (model.worker_code, staff.c.name), filters.worker)
        query = material_search(query, (model.process_code, crafts.c.name), filters.process)
        return query.where(item.unit_usage.is_not(None)) if ordinary else query

    staff = staff_labels_projection("workers")
    crafts = staff_labels_projection("processes")
    source = union_all(lines(Assignment, AssignmentItem), lines(Repair, RepairItem)).subquery()
    keys = ("date", "task_id", "item_code")
    by = [source.c[key] for key in keys]
    totals = select(*by, func.max(source.c.unit_usage).label("unit_usage"), func.sum(source.c.used).label("used"),
                    func.sum(source.c.replacement).label("replacement")).group_by(*by).subquery()
    query, task = _join_task(select(totals), totals.c.task_id, filters, item=totals.c.item_code)
    query = query.where(task.operation_node_code == "OP-ASSEMBLY").add_columns(
        func.coalesce(totals.c.used // func.nullif(totals.c.unit_usage, 0), 0).label("assemblies"),
        (totals.c.used + totals.c.replacement).label("consumed"))
    return ReportData("配件消耗表", (DAY, PLAN, FACTORY, number("assemblies", "装配数"), Column("material", "配件"),
                      number("unit_usage", "单件用量"), number("used", "投入"), number("replacement", "换件"),
                      number("consumed", "消耗")), query, keys)


def _quality(session, actor, filters):
    # Use inspection as the unique root. Main inspections can combine multiple workers' outputs.
    workers = staff_labels_projection("workers", include_pay_type=True)
    kind = filters.report_type
    result = InspectionResult
    query = select(Inspection.no.label("inspection_no"), workers.c.name.label("worker_name"),
                   _operation(session, Inspection.qc_node_code).label("operation_name"),
                   Inspection.received_quantity.label("received"), *_results()).select_from(Inspection).outerjoin(
        QualityAssignment, QualityAssignment.inspection_no == Inspection.no,
    ).outerjoin(workers, workers.c.code == QualityAssignment.inspector_worker_code).outerjoin(
        result, result.inspection_no == Inspection.no,
    ).join(Stock, Stock.id == Inspection.stock_id).where(inspection_visibility(session, actor))
    query, task = _join_task(query, Inspection.task_id, filters, qc=True, item=Stock.item_code)
    query = material_search(query, (workers.c.code, workers.c.name), filters.worker)
    if filters.process:
        records = select(ProcessingRecord.no, func.coalesce(Repair.process_code, Assignment.process_code).label("code")
                         ).outerjoin(Repair, Repair.no == ProcessingRecord.repair_no).outerjoin(
            Assignment, Assignment.no == ProcessingRecord.assignment_no).subquery()
        processes = staff_labels_projection("processes")
        query = query.join(records, records.c.no == Inspection.processing_record_no).join(
            processes, records.c.code == processes.c.code)
        query = material_search(query, (processes.c.code, processes.c.name), filters.process)
    key = ("inspection_no",)
    if kind == "quality":
        query = query.add_columns(
            _day(Inspection.created_at).label("date"), _operation(session, task.operation_node_code).label("sender"),
            Inspection.quantity, (Inspection.quantity - Inspection.received_quantity
                                  + func.coalesce(result.lost_quantity, 0)).label("lost"))
        return ReportData("质检表", (DAY, INSPECTION, Column("sender", "送检工序"), OPERATION, FACTORY, MATERIAL,
                          number("quantity", "送检"), number("received", "实收"), *QUALITY, number("lost", "遗失")),
                          query, key)
    query = query.where(QualityAssignment.no.is_not(None))
    if kind == "qc_workers":
        return ReportData("派检表", (DAY, OPERATION, INSPECTOR, INSPECTION, FACTORY, MATERIAL,
                          number("received", "派检数"), *QUALITY),
                          query.add_columns(_day(QualityAssignment.created_at).label("date")), key)
    # ProcessingRecord.actual_work_hours belongs to the producer, never to the inspector.
    query = query.where(result.no.is_not(None)).add_columns(
        _day(result.created_at).label("date"), cast(None, Numeric).label("amount"))
    if kind == "hourly":
        query = query.where(workers.c.pay_type == "time").add_columns(
            cast(None, Numeric).label("hours"), cast(None, Numeric).label("hour_price"))
        return ReportData("计时表", (DAY, OPERATION, INSPECTOR, INSPECTION, FACTORY, MATERIAL, *HOURS), query, key)
    query = query.where(workers.c.pay_type == "piece").add_columns(cast(None, Numeric).label("unit_price"))
    return ReportData("计件表", (DAY, OPERATION, INSPECTOR, FACTORY, MATERIAL, number("received", "检验数"),
                      number("unit_price", "单价"), AMOUNT), query, key)


def department_report_dataset(session, actor, department, filters, *, export=False):
    p.require_report(actor, department, filters.report_type, export)
    if department not in {"qc", "stamp", "polishing", "machining", "assembly", "outsource"}:
        raise DomainError("report_scope_denied", "该部门不提供工序报表", status_code=403)
    if department == "qc":
        return _quality(session, actor, filters)
    if filters.report_type == "issues":
        return _stamp(session, actor, filters)
    if filters.report_type == "components":
        return _components(session, actor, filters)
    return _dispatch(session, actor, department, filters)
