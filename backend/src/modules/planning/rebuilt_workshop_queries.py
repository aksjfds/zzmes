"""Scoped execution lists and bounded live-source choices for the new command contracts."""

from domain import permissions as p
from domain.time import business_iso
from sqlalchemy import String, and_, case, func, literal, or_, select, union_all

from modules.engineering.node_api import covered_workshop_codes, permitted_nodes
from modules.engineering.rebuilt_planning_api import material_labels_projection, process_set_members_projection
from modules.errors import DomainError
from modules.organization.planning_catalog import dispatch_workers_projection, staff_labels_projection, staff_scope
from modules.planning.rebuilt_document_feed import returned_quantity
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_read_paging import numbered_query, read_list_page
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    Inspection,
    InspectionResult,
    InspectionResultOutput,
    OperationTask,
    ProcessingRecord,
    QualityAssignment,
    Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    Stock,
    StockInOperation,
    StockProgressOperation,
    StockProgressProcess,
    StockSourceBalance,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_assignments import repair_receipt_sources
from modules.planning.rebuilt_execution_facts import (
    quality_result_permission, inspection_action,
    HeldSource,
    discover_execution,
    execution_rows,
    found,
    live_sources,
    stock_rows,
)
from modules.planning.rebuilt_operation_access import (
    require_assignment_access,
    require_inspection_access,
    require_task_access,
)
from modules.planning.rebuilt_record_scope import (
    direct_transfer_visibility,
    operation_stock_visibility,
    task_visibility,
)


def require_execution_reader(session, actor, binding, *, for_submission=False):
    assignment, repair, task = execution_rows(session, binding)
    if actor.department_code == "qc":
        if binding.inspection_no is None:
            raise DomainError("inspection_scope_denied", "本执行单尚无实际送检单", status_code=403)
        inspection = found(session, Inspection, binding.inspection_no)
        p.require_grant(actor.permissions, p.QC_HISTORY, p.QC_ASSIGN, p.QC_RECEIVE,
                        quality_result_permission(session, binding))
        if inspection.sent_at is None:
            raise DomainError("inspection_not_sent", "送检单尚未发出", status_code=403)
        require_inspection_access(session, actor, inspection, None)
    else:
        permissions = (p.REPAIR_RETURN if repair else p.GRIND_ISSUE,) if for_submission else (
            p.DEPARTMENT_WORK_ORDER_VIEW, *p.DISPATCH_READ,
        )
        p.require_grant(actor.permissions, *permissions)
        if repair or assignment:
            require_assignment_access(session, actor, task, repair or assignment, None)
        else:
            require_task_access(session, actor, task, None)


def _page(session, statement, key, before_no, limit, *, root_index=0):
    if type(limit) is not int or not 1 <= limit <= 200:
        raise DomainError("read_limit_invalid", "读取条数须在1至200之间", status_code=422)
    if before_no is not None:
        statement = statement.where(key < before_no)
    rows = session.execute(statement.order_by(None).order_by(key.desc()).limit(limit + 1)).all()
    following = rows[limit - 1][root_index].no if len(rows) > limit else None
    return rows[:limit], following


def _production_scope(session, actor, task_id, statement, process_column):
    task = found(session, OperationTask, task_id)
    require_task_access(session, actor, task, p.DEPARTMENT_WORK_ORDER_VIEW)
    processes = staff_labels_projection("processes")
    shops = covered_workshop_codes(session, actor.scope, operation_node_code=task.operation_node_code)
    allowed = select(processes.c.code).where(staff_scope(processes.c, actor.department_code, shops))
    return statement.where(process_column.in_(allowed))


def _with_submission(query, match, worker_code):
    workers = staff_labels_projection("workers", include_pay_type=True)
    return query.join(workers, workers.c.code == worker_code).outerjoin(ProcessingRecord, match).outerjoin(
        Inspection, Inspection.processing_record_no == ProcessingRecord.no,
    ).outerjoin(InspectionResult, InspectionResult.processing_record_no == ProcessingRecord.no).add_columns(
        workers.c.pay_type, ProcessingRecord.no, Inspection.no, InspectionResult.no,
    )


def _execution_row(assignment, execution, pay_type, record_no, inspection_no, result_no):
    return {
        "no": execution.no, "task_id": assignment.task_id, "process_code": assignment.process_code,
        "worker_code": execution.worker_code, "quantity": execution.quantity,
        "pay_type": pay_type, "created_at": business_iso(execution.created_at), "processing_record_no": record_no,
        "inspection_no": inspection_no, "inspection_result_no": result_no,
    }


def list_assignments(session, actor, task_id, *, page_number=None, before_no=None, limit=50):
    query = _production_scope(session, actor, task_id, select(Assignment).where(Assignment.task_id == task_id),
                              Assignment.process_code)
    query = _with_submission(query, (ProcessingRecord.assignment_no == Assignment.no)
                             & ProcessingRecord.repair_no.is_(None), Assignment.worker_code)
    query, total = numbered_query(session, query, (Assignment.no,), page_number, limit, has_cursor=before_no is not None)
    rows, following = _page(session, query, Assignment.no, before_no, limit)
    return {"data": [{**_execution_row(row, row, *links), "output_stock_id": row.output_stock_id}
                     for row, *links in rows], "total": total, "next_before_no": following}


def list_repairs(session, actor, task_id, *, page_number=None, before_no=None, limit=50):
    query = _production_scope(session, actor, task_id, select(Repair).where(Repair.task_id == task_id),
                              Repair.process_code)
    query = _with_submission(query, ProcessingRecord.repair_no == Repair.no, Repair.worker_code)
    query, total = numbered_query(session, query, (Repair.no,), page_number, limit, has_cursor=before_no is not None)
    rows, following = _page(session, query, Repair.no, before_no, limit)
    return {"data": [{
        **_execution_row(repair, repair, *links), "assignment_no": repair.assignment_no,
        "source_inspection_result_no": repair.source_inspection_result_no,
    } for repair, *links in rows], "total": total, "next_before_no": following}


def _inspection_work(permissions):
    # 无历史权限时，仅列出该账户仍需办理的送检单。
    assigned = and_(QualityAssignment.no.is_not(None), InspectionResult.no.is_(None))
    recheck = or_(Repair.no.is_not(None), inspection_action("stamp_reinspect"))
    transferred = select(MaterialMoveLine.id).where(MaterialMoveLine.inspection_result_no == InspectionResult.no)
    return or_(
        and_(p.QC_RECEIVE in permissions, Inspection.received_at.is_(None)),
        and_(p.QC_ASSIGN in permissions, Inspection.received_at.is_not(None), QualityAssignment.no.is_(None)),
        and_(p.QC_INSPECT in permissions, assigned, ~recheck),
        and_(p.QC_REINSPECT in permissions, assigned, recheck),
        and_(p.QC_GOOD in permissions, Inspection.inspection_type == "process", InspectionResult.passed_quantity > 0,
             ~transferred.where(MaterialMoveLine.result_type == "passed").exists()),
        and_(p.QC_REPAIR_ORIGINAL in permissions, InspectionResult.repair_quantity > 0,
             ~transferred.where(MaterialMoveLine.result_type == "repair").exists()),
    )


def _inspection_query(session, actor):
    p.require_grant(actor.permissions, *p.INSPECTION_READ)
    if actor.actor_role != "production" or actor.department_code != "qc":
        raise DomainError("inspection_scope_denied", "只能查看本部门授权的检验单", status_code=403)
    query = select(Inspection, ProcessingRecord, Assignment, Repair, QualityAssignment, InspectionResult).select_from(Inspection)
    query = query.outerjoin(ProcessingRecord, ProcessingRecord.no == Inspection.processing_record_no).outerjoin(
        Assignment, Assignment.no == ProcessingRecord.assignment_no,
    ).outerjoin(Repair, Repair.no == ProcessingRecord.repair_no).outerjoin(QualityAssignment, QualityAssignment.inspection_no == Inspection.no).outerjoin(
        InspectionResult, InspectionResult.inspection_no == Inspection.no,
    )
    shops = covered_workshop_codes(session, actor.scope)
    query = query.where(Inspection.sent_at.is_not(None), Inspection.inspection_workshop_code.in_(shops))
    if p.QC_HISTORY not in actor.permissions:
        query = query.where(_inspection_work(actor.permissions))
    return query


def list_inspections(session, actor, *, page_number=None, state, before_no=None, limit=50):
    if state == "inspected":
        p.require_grant(actor.permissions, p.QC_HISTORY)
    tasks = task_plan_statement(OperationTask.id).subquery()
    query = _inspection_query(session, actor).join(tasks, tasks.c.id == Inspection.task_id)
    workers = staff_labels_projection("workers")
    query = query.outerjoin(workers, workers.c.code == QualityAssignment.inspector_worker_code)
    labels = material_labels_projection()
    query = query.join(Stock, Stock.id == Inspection.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).add_columns(Stock.item_code, labels.c.item_name, labels.c.product_name, Stock.product_code, Stock.version, Stock.edition)
    transfers = select(MaterialMoveLine.id).where(MaterialMoveLine.inspection_result_no == InspectionResult.no)
    query = query.add_columns(
        tasks.c.frozen, workers.c.name.label("inspector_name"), inspection_action("stamp_reinspect"),
        *(transfers.where(MaterialMoveLine.result_type == kind).exists() for kind in ("passed", "repair", "scrap")),
    )
    if state is not None:
        progress = case(
            (InspectionResult.no.is_not(None), "inspected"),
            (QualityAssignment.no.is_not(None), "assigned"),
            (Inspection.received_at.is_not(None), "unassigned"),
            else_="pending",
        )
        query = query.where(progress == state)
    query, total = numbered_query(session, query, (Inspection.no,), page_number, limit, has_cursor=before_no is not None)
    rows, following = _page(session, query, Inspection.no, before_no, limit)
    return {"data": [{
        "item_code": item_code, "item_name": item_name, "product_name": product_name, "submitted_quantity": inspection.quantity, "frozen": frozen,
        "product_code": product_code, "version": version, "edition": edition,
        "no": inspection.no, "processing_record_no": inspection.processing_record_no, "assignment_no": assignment.no if assignment else None,
        "is_reinspection": bool(repair or direct_recheck),
        "repair_no": repair.no if repair else None, "qc_task_id": inspection.qc_task_id,
        "inspection_type": inspection.inspection_type, "qc_node_code": inspection.qc_node_code,
        "inspection_workshop_code": inspection.inspection_workshop_code,
        "quantity": inspection.received_quantity or inspection.quantity, "created_at": business_iso(inspection.created_at),
        "received_at": business_iso(inspection.received_at) if inspection.received_at else None,
        "quality_assignment_no": quality.no if quality else None, "inspection_result_no": result.no if result else None,
        "inspector_name": inspector_name, "scrap_transferred": scrap_transferred,
        "passed_transferred": passed_transferred, "repair_transferred": repair_transferred,
        **{f"{kind}_quantity": getattr(result, f"{kind}_quantity") if result else None
           for kind in ("passed", "repair", "scrap", "lost")},
    } for (inspection, record, assignment, repair, quality, result, item_code, item_name, product_name,
           product_code, version, edition, frozen, inspector_name, direct_recheck, passed_transferred, repair_transferred, scrap_transferred) in rows],
        "total": total, "next_before_no": following}


def list_quality_assignments(session, actor, inspection_no, *, before_no=None, limit=50):
    query = _inspection_query(session, actor).where(Inspection.no == inspection_no, QualityAssignment.no.is_not(None))
    rows, following = _page(session, query, QualityAssignment.no, before_no, limit, root_index=4)
    return {"data": [{
        "no": quality.no, "inspection_no": inspection.no, "inspector_worker_code": quality.inspector_worker_code,
        "quantity": inspection.received_quantity, "created_at": business_iso(quality.created_at),
        "inspection_result_no": result.no if result else None,
    } for inspection, record, assignment, repair, quality, result in rows], "next_before_no": following}


def _source_rows(session, sources):
    sources = tuple(sources)
    stocks = stock_rows(session, [source.balance.stock_id for source in sources])
    quantities = {row.source_ledger_line_id: row.reserved_quantity for row in session.scalars(
        select(StockSourceBalance).where(StockSourceBalance.source_ledger_line_id.in_(
            [source.source_ledger_line_id for source in sources],
        )),
    )}
    return [{
        "stock_in_operation_id": source.balance.id, "source_ledger_line_id": source.source_ledger_line_id,
        "stock_id": source.balance.stock_id, "item_code": stocks[source.balance.stock_id].item_code,
        "progress_id": source.balance.progress_id, "quantity": source.quantity,
        "reserved_quantity": quantities[source.source_ledger_line_id],
        "available_quantity": source.quantity - quantities[source.source_ledger_line_id],
    } for source in sources]


def _idle_material():
    return and_(
        StockInOperation.work_status == "idle", StockInOperation.processing_worker_code.is_(None),
        StockInOperation.inspection_worker_code.is_(None), StockInOperation.quality_status.in_(("unclassified", "passed")),
        StockInOperation.quantity > StockInOperation.reserved_quantity,
    )


def _require_dispatch_reader(actor):
    if p.GRIND_ASSIGN not in actor.permissions:
        p.require_grant(actor.permissions, p.MATERIAL_VIEW)
        p.require_grant(actor.permissions, *p.DISPATCH_READ)
    if (actor.actor_role != "production"
            or not actor.department_code or actor.department_code in {"warehouse", "qc"}):
        raise DomainError("dispatch_scope_denied", "仅负责生产派工的人员可查询派工资料", status_code=403)


def _dispatch_executions(session, actor):
    def documents(model, kind, match):
        mode = literal(None).cast(Inspection.inspection_type.type)
        if model is Repair:
            mode = case((Repair.assignment_no.is_(None), "main"),
                        (InspectionResult.inspection_no.is_(None), "direct"), else_="process")
        query = select(
            literal(kind).label("kind"), model.no, model.worker_code, model.quantity, model.created_at,
            model.created_ledger_no, model.task_id, model.process_code, mode.label("repair_mode"),
            ProcessingRecord.no.label("processing_record_no"),
            ProcessingRecord.created_ledger_no.label("submission_ledger_no"),
        ).select_from(model)
        if model is Repair:
            query = query.join(InspectionResult, Repair.source_inspection_result_no == InspectionResult.no)
        return query.outerjoin(ProcessingRecord, match)

    jobs = union_all(
        documents(Assignment, "assignment", and_(ProcessingRecord.assignment_no == Assignment.no,
                                                 ProcessingRecord.repair_no.is_(None))),
        documents(Repair, "repair", ProcessingRecord.repair_no == Repair.no),
    ).subquery()
    processes = staff_labels_projection("processes")
    workers = staff_labels_projection("workers", include_pay_type=True)
    shops = covered_workshop_codes(session, actor.scope)
    return select(
        jobs, processes.c.name.label("process_name"), workers.c.name.label("worker_name"), workers.c.pay_type,
    ).select_from(jobs).join(OperationTask, OperationTask.id == jobs.c.task_id).join(
        processes, processes.c.code == jobs.c.process_code,
    ).join(workers, workers.c.code == jobs.c.worker_code).where(
        task_visibility(session, actor),
        staff_scope(processes.c, actor.department_code, shops),
        staff_scope(workers.c, actor.department_code, shops),
    ).subquery()


def _dispatch_group_key():
    balance = StockInOperation
    # Keep inspection tickets on their execution row until QC receives the material.
    # Main inspections without an execution still belong to a separate material balance.
    execution_ticket = select(StockSourceBalance.source_ledger_line_id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).join(Inspection, Inspection.created_ledger_no == OperationLedgerLine.ledger_no).where(
        StockSourceBalance.stock_in_operation_id == balance.id, StockSourceBalance.remaining_quantity > 0,
        Inspection.processing_record_no.is_not(None), Inspection.received_at.is_(None),
    ).correlate(balance).exists()
    per_execution = or_(
        balance.work_status.in_(("processing", "pending_transfer")),
        and_(balance.work_status == "pending_inspection", execution_ticket),
    )
    separate_id = case((~per_execution, balance.id))
    return (balance.task_id, balance.stock_id, balance.progress_id,
            balance.quality_status, separate_id.label("separate_id"))


def _balance_executions(session, actor, balance_id, jobs):
    key = _dispatch_group_key()
    visible = and_(
        StockInOperation.department_code == actor.department_code, StockInOperation.quantity > 0,
        operation_stock_visibility(session, actor),
    )
    anchor = select(*key).where(StockInOperation.id == balance_id, visible).subquery()
    *dimensions, separate_id = key
    same_group = and_(
        *(field == anchor.c[field.key] for field in dimensions),
        separate_id.is_not_distinct_from(anchor.c.separate_id),
    )
    # A balance may hold several documents, and one document can supply several component rows.
    live = select(OperationLedgerLine.ledger_no).select_from(StockInOperation).join(anchor, same_group).join(
        StockSourceBalance, StockSourceBalance.stock_in_operation_id == StockInOperation.id,
    ).join(OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id).where(
        StockSourceBalance.remaining_quantity > 0, visible,
    ).correlate(None).cte()
    returned = select(MaterialMoveLine.inspection_result_no).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).where(MaterialMove.received_ledger_no.in_(select(live.c.ledger_no)))
    return or_(
        jobs.c.created_ledger_no.in_(select(live.c.ledger_no)),
        jobs.c.submission_ledger_no.in_(select(live.c.ledger_no)),
        Inspection.created_ledger_no.in_(select(live.c.ledger_no)),
        InspectionResult.created_ledger_no.in_(select(live.c.ledger_no)),
        InspectionResult.no.in_(returned),
    )


def _repair_available(balance_id):
    received = select(MaterialMoveLine.id).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).where(
        MaterialMoveLine.inspection_result_no == InspectionResult.no,
        MaterialMove.move_type == "repair_transfer", MaterialMove.received_at.is_not(None),
    ).exists()
    pending = True if balance_id is None else select(StockInOperation.id).where(
        StockInOperation.id == balance_id, StockInOperation.work_status == "pending_repair",
    ).exists()
    return and_(
        pending, InspectionResult.repair_quantity > 0,
        or_(Inspection.inspection_type == "process", Inspection.no.is_(None)),
        or_(InspectionResult.quality_assignment_no.is_(None), received),
        ~select(Repair.no).where(Repair.source_inspection_result_no == InspectionResult.no).exists(),
    )


def list_dispatch_executions(session, actor, *, worker_code, balance_id, pending, cursor, page_number, limit):
    _require_dispatch_reader(actor)
    if (worker_code is None) == (balance_id is None):
        raise DomainError("execution_filter_invalid", "请选择一名工人或一行物料", status_code=422)
    jobs = _dispatch_executions(session, actor)
    labels = material_labels_projection()
    facts = task_plan_statement(
        jobs, OperationTask.operation_node_code, OperationTask.item_code, labels.c.item_name,
        Inspection.no.label("inspection_no"), InspectionResult.no.label("inspection_result_no"),
        Inspection.sent_at.is_not(None).label("inspection_sent"),
        func.coalesce(_repair_available(balance_id), False).label("can_repair"),
    ).join(jobs, jobs.c.task_id == OperationTask.id).join(labels, and_(
        labels.c.product_code == OperationTask.product_code, labels.c.version == OperationTask.version,
        labels.c.item_code == OperationTask.item_code,
    )).outerjoin(Inspection, Inspection.processing_record_no == jobs.c.processing_record_no).outerjoin(
        InspectionResult, InspectionResult.processing_record_no == jobs.c.processing_record_no,
    )
    if not actor.permissions.intersection((p.GRIND_ASSIGN, p.GRIND_ISSUE, p.GRIND_RESULT)):
        facts = facts.where(or_(jobs.c.kind == "repair", _repair_available(balance_id)))
    if balance_id is not None:
        p.require_grant(actor.permissions, p.MATERIAL_VIEW)
        facts = facts.where(_balance_executions(session, actor, balance_id, jobs))
    else:
        facts = facts.where(jobs.c.worker_code == worker_code)
    if pending:
        facts = facts.where(Inspection.no.is_(None), InspectionResult.no.is_(None))
    data = facts.subquery()
    query = select(*(data.c[key] for key in (
        "kind", "no", "task_id", "operation_node_code", "plan_no", "item_code", "item_name", "worker_name",
        "process_name", "pay_type", "quantity", "created_at", "processing_record_no", "inspection_no",
        "inspection_sent", "inspection_result_no", "can_repair", "repair_mode",
    )))
    rows, following, total = read_list_page(session, query, ("created_at", "kind", "no"), descending=True,
                                            page_number=page_number, cursor=cursor, limit=limit)
    for row in rows:
        row["created_at"] = business_iso(row["created_at"])
    return {"data": rows, "total": total, "next_cursor": following}


def list_dispatch_workers(session, actor, *, keyword, cursor, page_number, limit):
    _require_dispatch_reader(actor)
    if actor.department_code == "outsource" and "OP-OUTSOURCE" not in permitted_nodes(session, actor.scope):
        raise DomainError("staff_scope_denied", "无权访问委外档案", status_code=403)
    workers = dispatch_workers_projection()
    query = select(workers).where(
        workers.c.department_code == actor.department_code,
        staff_scope(workers.c, actor.department_code, covered_workshop_codes(session, actor.scope)),
    )
    if keyword.strip():
        query = query.where(or_(*(field.icontains(keyword.strip(), autoescape=True) for field in (
            workers.c.name, workers.c.code, workers.c.workshop_name,
        ))))
    rows, following, total = read_list_page(session, query, ("code",), page_number=page_number, cursor=cursor, limit=limit)
    if rows:
        jobs = _dispatch_executions(session, actor)
        summary = select(
            jobs.c.worker_code, func.count(),
        ).select_from(jobs).outerjoin(
            Inspection, Inspection.processing_record_no == jobs.c.processing_record_no,
        ).outerjoin(InspectionResult, InspectionResult.processing_record_no == jobs.c.processing_record_no).where(
            jobs.c.worker_code.in_([row["code"] for row in rows]),
            Inspection.no.is_(None), InspectionResult.no.is_(None),
        ).group_by(jobs.c.worker_code)
        counts = dict(session.execute(summary).all())
        for row in rows:
            row["pending_count"] = counts.get(row["code"], 0)
    return {"data": rows, "total": total, "next_cursor": following}


def list_dispatch_materials(session, actor, *, keyword, workshop_code, cursor, page_number, limit):
    _require_dispatch_reader(actor)
    nodes = permitted_nodes(session, actor.scope, workshop_code=workshop_code)
    labels = material_labels_projection()
    balance = StockInOperation
    workers = staff_labels_projection("workers")
    members = process_set_members_projection()
    completed = select(StockProgressProcess.process_code).where(
        StockProgressProcess.progress_id == balance.progress_id,
        StockProgressProcess.task_id == OperationTask.id,
    ).correlate(balance, OperationTask)
    remaining = select(members.c.process_code).where(
        members.c.process_set_id == OperationTask.process_set_id, ~members.c.process_code.in_(completed),
    ).correlate(OperationTask, balance)
    processing_done = and_(completed.exists(), ~remaining.exists())
    unfinished = ~select(StockProgressOperation.progress_id).where(
        StockProgressOperation.progress_id == balance.progress_id,
        StockProgressOperation.node_code == OperationTask.node_code,
    ).exists()
    ready_for_main = and_(p.MAIN_INSPECTION in actor.permissions, _idle_material(), unfinished, processing_done,
                          balance.quality_status == "passed")
    group = _dispatch_group_key()
    query = task_plan_statement(
        balance.id, balance.task_id, OperationTask.operation_node_code,
        func.concat_ws(":", *group).cast(String).label("row_key"),
        func.min(balance.id).over(partition_by=group).label("group_id"),
        case((func.count().over(partition_by=group) == 1, workers.c.name)).label("worker_name"),
        Stock.product_code, Stock.version, Stock.edition, Stock.item_code, labels.c.item_name, labels.c.product_name,
        case((balance.work_status == "pending_transfer", "processing"), else_=balance.work_status).label("work_status"),
        balance.quality_status,
        func.sum(balance.quantity).over(partition_by=group).label("quantity"),
        func.sum(balance.quantity - balance.reserved_quantity).over(partition_by=group).label("available_quantity"),
        balance.progress_id, OperationTask.process_set_id,
        and_(_idle_material(), unfinished, ~processing_done).label("ready"),
        ready_for_main.label("ready_for_main"),
    ).join(balance, balance.task_id == OperationTask.id).outerjoin(
        workers, workers.c.code == balance.processing_worker_code,
    ).join(Stock, Stock.id == balance.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).where(
        OperationTask.department_code == actor.department_code, OperationTask.operation_node_code.in_(nodes),
        balance.department_code == actor.department_code, balance.quantity > 0, operation_stock_visibility(session, actor),
    )
    if p.GRIND_ASSIGN not in actor.permissions:
        statuses = []
        if actor.permissions.intersection((p.REPAIR_ASSIGN, p.STAMP_REINSPECT)):
            statuses.append("pending_repair")
        if actor.permissions.intersection((p.GRIND_ISSUE, p.GRIND_RESULT, p.REPAIR_RETURN, p.REPAIR_RESULT)):
            statuses.extend(("processing", "pending_transfer", "pending_inspection"))
        query = query.where(or_(balance.work_status.in_(statuses), ready_for_main))
    facts = query.subquery()
    dispatch_ready = and_(facts.c.ready, facts.c.status == "published")
    selectable = and_(dispatch_ready, facts.c.frozen.is_(False))
    query = select(
        facts.c.id, facts.c.row_key, facts.c.task_id, facts.c.operation_node_code, facts.c.plan_no, facts.c.product_code,
        facts.c.version, facts.c.edition, facts.c.item_code, facts.c.item_name, facts.c.product_name,
        facts.c.work_status, facts.c.quality_status, facts.c.quantity,
        facts.c.progress_id, facts.c.process_set_id, facts.c.ready_for_main,
        facts.c.available_quantity, facts.c.worker_name, facts.c.status, facts.c.frozen, selectable.label("selectable"),
        dispatch_ready.label("dispatch_ready"),
    ).where(facts.c.id == facts.c.group_id)
    if p.MATERIAL_VIEW not in actor.permissions or workshop_code is not None:
        query = query.where(selectable)
    if keyword.strip():
        query = query.where(or_(*(field.icontains(keyword.strip(), autoescape=True) for field in (
            facts.c.plan_no, facts.c.product_code, facts.c.item_code, facts.c.item_name,
        ))))
    rows, following, total = read_list_page(session, query, ("row_key",), page_number=page_number, cursor=cursor, limit=limit)
    if rows:
        _attach_progress(session, rows, members)
    return {"data": rows, "total": total, "next_cursor": following}


def _attach_progress(session, rows, members):
    progress, required, repairs = {}, {}, {}
    for progress_id, code in session.execute(select(StockProgressProcess.progress_id, StockProgressProcess.process_code)
            .where(StockProgressProcess.progress_id.in_({row["progress_id"] for row in rows}))):
        progress.setdefault(progress_id, set()).add(code)
    for set_id, code in session.execute(select(members.c.process_set_id, members.c.process_code)
            .where(members.c.process_set_id.in_({row["process_set_id"] for row in rows}))
            .order_by(members.c.process_set_id, members.c.step_no)):
        required.setdefault(set_id, []).append(code)
    processes = staff_labels_projection("processes")
    codes = set().union(*progress.values(), *required.values())
    names = dict(session.execute(select(processes.c.code, processes.c.name).where(processes.c.code.in_(codes))).all())
    pending = [row["id"] for row in rows if row["work_status"] == "pending_repair"]
    stamp_returns = {}
    if pending:
        for balance_id, number, direct, quantity in session.execute(_main_repair_receipts(pending)):
            if direct:
                stamp_returns.setdefault(balance_id, []).append({"result_no": number, "quantity": int(quantity)})
            repairs.setdefault(balance_id, []).append(number)
    for row in rows:
        passed = progress.get(row.pop("progress_id"), set())
        route = required.get(row.pop("process_set_id"), [])
        remaining = [code for code in route if code not in passed]
        completed = [code for code in route if code in passed] + sorted(passed.difference(route))
        row.update(completed_processes=completed, remaining_processes=remaining,
                   process_names={code: names[code] for code in completed + remaining},
                   stamp_returns=stamp_returns.get(row["id"], []), main_repair_results=repairs.get(row["id"], []))


def _main_repair_receipts(balance_ids):
    return select(
        StockSourceBalance.stock_in_operation_id, InspectionResult.no,
        inspection_action("stamp_output", "stamp_reinspect"), func.sum(StockSourceBalance.remaining_quantity),
    ).select_from(StockSourceBalance).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).join(MaterialMove, MaterialMove.received_ledger_no == OperationLedgerLine.ledger_no).join(
        MaterialMoveLine, MaterialMoveLine.move_no == MaterialMove.no,
    ).join(InspectionResult, InspectionResult.no == MaterialMoveLine.inspection_result_no).join(
        Inspection, Inspection.no == InspectionResult.inspection_no,
    ).where(
        StockSourceBalance.stock_in_operation_id.in_(balance_ids), StockSourceBalance.remaining_quantity > 0,
        MaterialMove.move_type == "repair_transfer", Inspection.inspection_type == "main",
    ).group_by(StockSourceBalance.stock_in_operation_id, InspectionResult.no, Inspection.created_ledger_no).order_by(InspectionResult.no)


def dispatch_source_options(session, actor, config, process_code, *, after_id, limit, balance_id=None):
    task = config.task
    require_task_access(session, actor, task, p.GRIND_ASSIGN)
    config.require_dispatch_process(session, process_code)
    components = config.components
    if balance_id is not None:
        balance = found(session, StockInOperation, balance_id)
        if balance.task_id != task.id or balance.department_code != task.department_code:
            raise DomainError("assignment_balance_denied", "该物料不属于当前任务")
        components = config.assembly_inputs(found(session, Stock, balance.stock_id).item_code)
    codes = {child.item_code for child in components} if components else {task.item_code}
    query = select(StockInOperation, Stock.item_code).join_from(
        StockInOperation, Stock, Stock.id == StockInOperation.stock_id,
    ).where(
        StockInOperation.task_id == task.id, StockInOperation.department_code == task.department_code,
        _idle_material(), StockInOperation.id > after_id,
        Stock.item_code.in_(codes),
    )
    if balance_id is not None and not components:
        query = query.where(StockInOperation.id == balance_id)
    if task.node_code is not None:
        query = query.where(~select(StockProgressOperation.progress_id).where(
            StockProgressOperation.progress_id == StockInOperation.progress_id,
            StockProgressOperation.node_code == task.node_code,
        ).exists())
    query = query.where(~select(StockProgressProcess.progress_id).where(
        StockProgressProcess.progress_id == StockInOperation.progress_id,
        StockProgressProcess.task_id != task.id,
    ).exists())
    completed = select(StockProgressProcess.progress_id).where(
        StockProgressProcess.progress_id == StockInOperation.progress_id,
    )
    if config.members:
        preceding = config.members[:config.members.index(process_code)]
        if preceding:
            passed_count = select(func.count()).select_from(StockProgressProcess).where(
                StockProgressProcess.progress_id == StockInOperation.progress_id,
                StockProgressProcess.task_id == task.id,
                StockProgressProcess.process_code.in_(preceding),
            ).scalar_subquery()
            query = query.where(passed_count == len(preceding))
        completed = completed.where(StockProgressProcess.process_code == process_code)
    query = query.where(~completed.exists())
    records = session.execute(query.order_by(StockInOperation.id).limit(limit + 1)).all()
    return {"data": [{
        "stock_in_operation_id": row.id, "stock_id": row.stock_id, "item_code": code,
        "progress_id": row.progress_id, "quantity": row.quantity, "reserved_quantity": row.reserved_quantity,
        "available_quantity": row.quantity - row.reserved_quantity,
    } for row, code in records[:limit]],
            "next_cursor": records[limit - 1][0].id if len(records) > limit else None,
            "converts_components": bool(components)}


def execution_source_options(session, actor, binding, config):
    require_execution_reader(session, actor, binding)
    assignment, repair, task = execution_rows(session, binding)
    converts = False
    if actor.department_code == "qc":
        inspection = found(session, Inspection, binding.inspection_no)
        if binding.quality_assignment_no:
            quality = found(session, QualityAssignment, binding.quality_assignment_no)
            sources = live_sources(session, quality.created_ledger_no, stock_id=inspection.stock_id,
                                   inspector_code=quality.inspector_worker_code)
        else:
            sources = live_sources(session, inspection.received_ledger_no or inspection.created_ledger_no,
                                   stock_id=inspection.stock_id)
    elif not (assignment or repair):
        raise DomainError("inspection_scope_denied", "主流程送检来源由品质部按送检单查看", status_code=403)
    elif binding.processing_record_no:
        record = found(session, ProcessingRecord, binding.processing_record_no)
        sources = live_sources(session, record.created_ledger_no, task_id=task.id,
                               stock_id=(repair or assignment).output_stock_id, worker_code=(repair or assignment).worker_code)
    else:
        execution = repair or assignment
        sources = live_sources(session, execution.created_ledger_no, task_id=task.id, worker_code=execution.worker_code)
        converts = not repair and bool(config.components) and any(
            source.balance.stock_id != execution.output_stock_id for source in sources
        )
    return {"data": _source_rows(session, sources), "converts_components": converts}


def repair_source_options(session, actor, result_no):
    binding = discover_execution(session, result_no=result_no)
    assignment, _, task = execution_rows(session, binding)
    if assignment:
        require_assignment_access(session, actor, task, assignment, p.REPAIR_ASSIGN)
    else:
        require_task_access(session, actor, task, p.REPAIR_ASSIGN)
    result = found(session, InspectionResult, result_no)
    return {"data": _source_rows(session, repair_receipt_sources(session, result))}


def read_result(session, actor, result_no):
    if actor.department_code == "qc":
        p.require_grant(actor.permissions, p.QC_HISTORY)
    binding = discover_execution(session, result_no=result_no)
    require_execution_reader(session, actor, binding)
    result = found(session, InspectionResult, result_no)
    record = found(session, ProcessingRecord, result.processing_record_no) if result.processing_record_no else None
    outputs = session.execute(select(InspectionResultOutput, OperationLedgerLine, StockInOperation).select_from(
        InspectionResultOutput,
    ).join(
        OperationLedgerLine, OperationLedgerLine.id == InspectionResultOutput.ledger_line_id,
    ).join(StockInOperation, StockInOperation.id == OperationLedgerLine.stock_in_operation_id).where(
        InspectionResultOutput.inspection_result_no == result.no,
    ).order_by(InspectionResultOutput.id))
    return {"data": {
        "no": result.no, "assignment_no": binding.assignment_no, "repair_no": binding.repair_no,
        "processing_record_no": result.processing_record_no, "quality_assignment_no": result.quality_assignment_no,
        "actual_work_hours": record.actual_work_hours if record else None,
        **{f"{kind}_quantity": getattr(result, f"{kind}_quantity") for kind in ("passed", "repair", "scrap", "lost")},
        "outputs": [{"result_type": output.result_type, "ledger_line_id": line.id,
                     "stock_in_operation_id": balance.id, "progress_id": balance.progress_id,
                     "quantity": line.quantity_delta} for output, line, balance in outputs],
    }}


def _transfer_scope(session, actor):
    if actor.actor_role != "production":
        raise DomainError("qc_transfer_reader_denied", "直接交接由生产或QC负责人员办理", status_code=403)
    p.require_grant(actor.permissions, *p.RESULT_TRANSFER_READ)
    return (direct_transfer_visibility(session, actor),)

def list_result_transfers(session, actor, *, page_number=None, state, before_no=None, limit=50):
    query = select(MaterialMove).where(
        MaterialMove.move_type.in_(("passed_transfer", "repair_transfer")), *_transfer_scope(session, actor),
    )
    if state is not None:
        query = query.where(MaterialMove.received_at.is_(None) if state == "pending"
                            else MaterialMove.received_at.is_not(None))
    query, total = numbered_query(session, query, (MaterialMove.no,), page_number, limit, has_cursor=before_no is not None)
    rows, following = _page(session, query, MaterialMove.no, before_no, limit)
    heads = [head for head, in rows]
    details = {}
    if heads:
        references = session.execute(select(
            MaterialMoveLine.move_no, MaterialMoveLine.inspection_result_no, MaterialMoveLine.result_type,
            InspectionResult.task_id, ProcessingRecord.assignment_no, ProcessingRecord.repair_no,
            func.coalesce(returned_quantity(InspectionResult.no, "passed"), InspectionResult.passed_quantity),
            func.coalesce(returned_quantity(InspectionResult.no, "repair"), InspectionResult.repair_quantity),
        ).select_from(MaterialMoveLine).join(
            InspectionResult, InspectionResult.no == MaterialMoveLine.inspection_result_no,
        ).outerjoin(ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no).where(MaterialMoveLine.move_no.in_([head.no for head in heads])).distinct())
        for number, result_no, kind, task_id, assignment_no, repair_no, passed, repair in references:
            if number in details:
                raise DomainError("qc_transfer_result_ambiguous", "同张直接交接关联了不同结果类别")
            details[number] = {"inspection_result_no": result_no, "result_type": kind, "task_id": task_id,
                               "assignment_no": assignment_no, "repair_no": repair_no,
                               "quantity": passed if kind == "passed" else repair}
    return {"data": [{"no": head.no, "move_type": head.move_type,
                      "from_department_code": head.from_department_code, "to_department_code": head.to_department_code,
                      "created_at": business_iso(head.created_at),
                      "received_at": business_iso(head.received_at) if head.received_at else None,
                      **details[head.no]} for head in heads], "total": total, "next_before_no": following}
