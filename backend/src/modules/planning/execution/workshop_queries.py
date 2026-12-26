"""Scoped execution lists and bounded live-source choices for the new command contracts."""

from domain import permissions as p
from domain.time import business_iso
from sqlalchemy import String, and_, case, func, literal, or_, select, union_all

from modules.engineering.node_api import covered_workshop_codes, permitted_nodes
from modules.engineering.planning_api import (
    assembly_components, assembly_nodes_projection, material_labels_projection, outsource_process_for_node,
    process_set_members_projection,
)
from modules.errors import DomainError
from modules.organization.planning_catalog import (
    active_outsource_process, dispatch_workers_projection, shared_worker_scope, staff_labels_projection, staff_scope,
)
from modules.planning.handoffs.queries import passed_return_steps
from modules.planning.execution.replacements import replacement_options
from modules.planning.handoffs.feed import move_received_quantity
from modules.planning.plans.queries import task_plan_statement
from modules.planning.common.read_paging import numbered_query, read_list_page
from modules.planning.execution.persistence import (
    Assignment,
    Inspection,
    InspectionResult,
    InspectionResultOutput,
    OperationTask,
    ProcessingRecord,
    QualityAssignment,
    Repair,
)
from modules.planning.materials.persistence import (
    MaterialMove,
    MaterialMoveLine,
    Stock,
    StockInDocument,
    StockInDocumentItem,
    StockInOperation,
    StockProgressOperation,
    StockProgressProcess,
    StockSourceBalance,
)
from modules.planning.ledger.persistence import OperationLedgerLine
from modules.planning.execution.assignments import repair_receipt_sources
from modules.planning.execution.facts import (
    quality_result_permission, inspection_action,
    HeldSource,
    discover_execution,
    execution_rows,
    result_executions,
    found,
    live_sources,
    stock_rows,
)
from modules.planning.operation_access import (
    require_assignment_access,
    require_inspection_access,
    require_task_access,
)
from modules.planning.ledger.record_scope import (
    direct_transfer_visibility,
    inspection_visibility,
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
        permissions = ((p.REPAIR_RETURN,) if repair else (p.GRIND_ISSUE, p.MAIN_INSPECTION)) if for_submission else (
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


def _production_scope(session, actor, task_id, statement, model):
    task = found(session, OperationTask, task_id)
    require_task_access(session, actor, task, p.DEPARTMENT_WORK_ORDER_VIEW)
    processes = staff_labels_projection("processes")
    shops = covered_workshop_codes(session, actor.scope, operation_node_code=task.operation_node_code)
    allowed = select(processes.c.code).where(staff_scope(processes.c, actor.department_code, shops))
    return statement.where(
        model.process_code.in_(allowed),
        shared_worker_scope(actor.department_code, shops, model.process_code, model.worker_code),
    )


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
                              Assignment)
    query = _with_submission(query, (ProcessingRecord.assignment_no == Assignment.no)
                             & ProcessingRecord.repair_no.is_(None), Assignment.worker_code)
    query, total = numbered_query(session, query, (Assignment.no,), page_number, limit, has_cursor=before_no is not None)
    rows, following = _page(session, query, Assignment.no, before_no, limit)
    return {"data": [{**_execution_row(row, row, *links), "output_stock_id": row.output_stock_id}
                     for row, *links in rows], "total": total, "next_before_no": following}


def list_repairs(session, actor, task_id, *, page_number=None, before_no=None, limit=50):
    query = _production_scope(session, actor, task_id, select(Repair).where(Repair.task_id == task_id),
                              Repair)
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
        and_(p.RETURN_CREATE in permissions, Inspection.inspection_type == "process", InspectionResult.passed_quantity > 0,
             ~transferred.where(MaterialMoveLine.result_type == "passed").exists()),
        and_(p.RETURN_CREATE in permissions, InspectionResult.repair_quantity > 0,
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


def _preview_passed_steps(session, records):
    numbers = [row["inspection_result_no"] for row in records if row["inspection_type"] == "process"
               and row["passed_quantity"] and not row["passed_transferred"]]
    if not numbers:
        return {}
    output = InspectionResultOutput
    line = select(
        output.inspection_result_no.label("id"), Inspection.task_id.label("target_task_id"),
        StockInOperation.progress_id.label("target_progress_id"),
    ).select_from(output).join(InspectionResult, InspectionResult.no == output.inspection_result_no).join(
        Inspection, Inspection.no == InspectionResult.inspection_no,
    ).join(OperationLedgerLine, OperationLedgerLine.id == output.ledger_line_id).join(
        StockInOperation, StockInOperation.id == OperationLedgerLine.stock_in_operation_id,
    ).where(output.inspection_result_no.in_(numbers), output.result_type == "passed").distinct()
    return passed_return_steps(session, line.subquery())


def list_inspections(session, actor, *, page_number=None, state, before_no=None, limit=50):
    if state == "inspected":
        p.require_grant(actor.permissions, p.QC_HISTORY)
    tasks = task_plan_statement(OperationTask.id, OperationTask.operation_node_code).subquery()
    query = _inspection_query(session, actor).join(tasks, tasks.c.id == Inspection.task_id)
    # 派工列表按实收记录分页，保留显式查询待接收单的接口能力。
    if state != "pending":
        query = query.where(Inspection.received_at.is_not(None))
    workers = staff_labels_projection("workers")
    query = query.outerjoin(workers, workers.c.code == QualityAssignment.inspector_worker_code)
    can_return = p.RETURN_CREATE in actor.permissions
    processes = staff_labels_projection("processes")
    if can_return:
        query = query.outerjoin(processes, processes.c.code == func.coalesce(Repair.process_code, Assignment.process_code))
    labels = material_labels_projection()
    query = query.join(Stock, Stock.id == Inspection.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.finishing_code == Stock.finishing_code, labels.c.item_code == Stock.item_code,
    )).add_columns(Stock.item_code, labels.c.item_name, labels.c.product_name, Stock.product_code, Stock.finishing_code, Stock.version)
    transfers = select(MaterialMoveLine.id).where(MaterialMoveLine.inspection_result_no == InspectionResult.no)
    query = query.add_columns(
        processes.c.name if can_return else literal(None), inspection_action("stamp_output") if can_return else literal(False),
        tasks.c.frozen, tasks.c.operation_node_code, tasks.c.plan_no,
        workers.c.name.label("inspector_name"), inspection_action("stamp_reinspect"),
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
    records = [{
        "repair_next_step": ("复检" if direct_recheck or stamp_output else process_name)
        if can_return and result and result.repair_quantity and not repair_transferred else None,
        "source_operation": source_operation, "plan_no": plan_no,
        "item_code": item_code, "item_name": item_name, "product_name": product_name, "submitted_quantity": inspection.quantity, "frozen": frozen,
        "product_code": product_code, "finishing_code": finishing_code, "version": version,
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
           product_code, finishing_code, version, process_name, stamp_output, frozen, source_operation, plan_no, inspector_name, direct_recheck,
            passed_transferred, repair_transferred, scrap_transferred) in rows]
    if can_return:
        steps = _preview_passed_steps(session, records)
        for row in records:
            row["passed_next_step"] = steps.get(row["inspection_result_no"])
    return {"data": records, "total": total, "next_before_no": following}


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
    return [{
        "stock_in_operation_id": source.balance.id, "source_ledger_line_id": source.source_ledger_line_id,
        "stock_id": source.balance.stock_id, "item_code": stocks[source.balance.stock_id].item_code,
        "progress_id": source.balance.progress_id, "quantity": source.quantity,
    } for source in sources]


def _idle_material():
    return and_(
        StockInOperation.work_status == "idle", StockInOperation.processing_worker_code.is_(None),
        StockInOperation.inspection_worker_code.is_(None), StockInOperation.quality_status.in_(("unclassified", "passed")),
        StockInOperation.quantity > 0,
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
            model.created_ledger_no, model.task_id, model.output_stock_id, model.process_code, mode.label("repair_mode"),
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
        case((processes.c.group_code == "G-ASSEMBLY", workers.c.workshop_code),
             else_=processes.c.workshop_code).label("process_workshop"),
    ).select_from(jobs).join(OperationTask, OperationTask.id == jobs.c.task_id).join(
        processes, processes.c.code == jobs.c.process_code,
    ).join(workers, workers.c.code == jobs.c.worker_code).where(
        task_visibility(session, actor),
        staff_scope(processes.c, actor.department_code, shops),
        staff_scope(workers.c, actor.department_code, shops),
    ).subquery()


def _dispatch_tickets(session, actor):
    # Keep open process inspections on the execution row without restoring any operation stock.
    item, origin = StockInDocumentItem, OperationLedgerLine
    return select(
        origin.stock_in_operation_id.label("balance_id"), Inspection.created_ledger_no.label("ledger_no"),
        item.quantity,
    ).select_from(item).join(StockInDocument, StockInDocument.id == item.stock_in_document_id).join(
        Inspection, Inspection.no == item.inspection_no,
    ).join(origin, origin.id == item.source_ledger_line_id).where(
        StockInDocument.quantity > 0, Inspection.processing_record_no.is_not(None),
        Inspection.received_at.is_(None), Inspection.reversed_by.is_(None), inspection_visibility(session, actor),
    ).cte()


def _in_execution():
    return StockInOperation.work_status.in_(("processing", "pending_transfer", "pending_inspection"))


def _assembly_input(actor):
    if actor.department_code != "assembly":
        return None
    # 首次装配时子件分别持料，送检时已经转换成装配体。后续工艺和返修保持独立。
    b = StockInOperation
    started = select(StockProgressProcess.progress_id).where(
        StockProgressProcess.progress_id == b.progress_id, StockProgressProcess.task_id == b.task_id,
    ).exists()
    nodes = assembly_nodes_projection()
    ids = select(b.id).join_from(b, OperationTask, OperationTask.id == b.task_id).join(
        Stock, Stock.id == b.stock_id,
    ).join(nodes, and_(
        nodes.c.route_id == OperationTask.route_id, nodes.c.code == OperationTask.node_code,
        nodes.c.target == OperationTask.item_code,
    )).where(
        b.department_code == actor.department_code, b.quality_status.in_(("passed", "unclassified")), ~started,
        or_(and_(_idle_material(), Stock.item_code != OperationTask.item_code), _in_execution()),
    ).cte()
    return b.id.in_(select(ids.c.id))


def _dispatch_group_key(assembly):
    balance = StockInOperation
    separate_id = case((~or_(_in_execution(), _idle_material()), balance.id))
    if assembly is not None:
        return (balance.task_id, case((assembly, 0), else_=balance.stock_id).label("stock_id"),
                case((assembly, 0), else_=balance.progress_id).label("progress_id"),
                case((assembly, "assembly"), else_=balance.quality_status).label("quality_status"),
                separate_id.label("separate_id"))
    return (balance.task_id, balance.stock_id, balance.progress_id,
            balance.quality_status, separate_id.label("separate_id"))


def _balance_executions(session, actor, balance_id, jobs):
    key = _dispatch_group_key(_assembly_input(actor))
    tickets = _dispatch_tickets(session, actor)
    physical = and_(StockInOperation.quantity > 0, operation_stock_visibility(session, actor))
    visible = and_(StockInOperation.department_code == actor.department_code,
                   or_(physical, StockInOperation.id.in_(select(tickets.c.balance_id))))
    anchor = select(*key).where(StockInOperation.id == balance_id).subquery()
    *dimensions, separate_id = key
    same_group = and_(
        *(field == anchor.c[field.key] for field in dimensions),
        separate_id.is_not_distinct_from(anchor.c.separate_id),
    )
    # A balance may hold several documents, and one document can supply several component rows.
    # Apply the full authorization predicate once to the matching group. An inaccessible
    # anchor must never expose its visible siblings.
    group_ids = select(StockInOperation.id, StockInOperation.work_status).join_from(
        StockInOperation, anchor, same_group,
    ).where(visible).cte()
    anchor_visible = select(group_ids.c.id).where(group_ids.c.id == balance_id).exists()
    # 空闲余额可作为派工入口，但其来源可能是上道已完成的加工结果。
    detail_ids = select(group_ids.c.id).where(group_ids.c.work_status != "idle")
    live = union_all(
        select(OperationLedgerLine.ledger_no).join_from(
            StockSourceBalance, OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
        ).where(StockSourceBalance.remaining_quantity > 0, StockSourceBalance.stock_in_operation_id.in_(detail_ids)),
        select(tickets.c.ledger_no).where(tickets.c.balance_id.in_(detail_ids)),
    ).cte()
    returned = select(MaterialMoveLine.inspection_result_no).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).where(MaterialMove.received_ledger_no.in_(select(live.c.ledger_no)))
    return and_(anchor_visible, or_(
        jobs.c.created_ledger_no.in_(select(live.c.ledger_no)),
        jobs.c.submission_ledger_no.in_(select(live.c.ledger_no)),
        Inspection.created_ledger_no.in_(select(live.c.ledger_no)),
        InspectionResult.created_ledger_no.in_(select(live.c.ledger_no)),
        InspectionResult.no.in_(returned),
    ))


def _repair_available(balance_id):
    received = select(MaterialMoveLine.id).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).where(
        MaterialMoveLine.inspection_result_no == InspectionResult.no,
        MaterialMove.move_type == "return_transfer", MaterialMoveLine.result_type == "repair", MaterialMove.received_at.is_not(None),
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


def _repair_receipts():
    return select(MaterialMoveLine.inspection_result_no.label("number"), MaterialMove.received_ledger_no).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).where(
        MaterialMoveLine.result_type == "repair",
        MaterialMove.move_type == "return_transfer", MaterialMove.received_at.is_not(None),
    ).distinct()


def _repair_source_quantities(balance_ids):
    # 直接录入按结果流水，质检回料按实收流水。先按来源流水合计，避免多行回料重复计算。
    return select(
        StockSourceBalance.stock_in_operation_id.label("balance_id"),
        OperationLedgerLine.ledger_no, func.sum(StockSourceBalance.remaining_quantity).label("quantity"),
    ).select_from(StockSourceBalance).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).where(
        StockSourceBalance.stock_in_operation_id.in_(balance_ids), StockSourceBalance.remaining_quantity > 0,
    ).group_by(StockSourceBalance.stock_in_operation_id, OperationLedgerLine.ledger_no).subquery()


def _pending_repair_quantities(session, balance_id, numbers):
    sources = _repair_source_quantities([balance_id])
    returned = _repair_receipts().where(MaterialMoveLine.inspection_result_no.in_(numbers)).subquery()
    query = select(InspectionResult.no, sources.c.quantity).outerjoin(
        returned, returned.c.number == InspectionResult.no,
    ).join(sources, sources.c.ledger_no == func.coalesce(
        returned.c.received_ledger_no, InspectionResult.created_ledger_no,
    )).where(InspectionResult.no.in_(numbers))
    return {number: int(quantity) for number, quantity in session.execute(query)}


def _repair_can_record(row, routed):
    return row["repair_mode"] == "direct" or (row["repair_mode"] == "process" and not routed)


def _dispatch_targets(session, actor, rows, configuration):
    task_ids = {row["task_id"] for row in rows if not row["inspection_no"] and not row["inspection_result_no"]}
    configs = configuration(session, task_ids) if configuration and task_ids else {}
    permitted, repairs = {}, {}
    for row in rows:
        process_code = row.pop("process_code")
        row.update(can_record=False, inspection_targets=[])
        config = configs.get(row["task_id"])
        if not config or row["inspection_no"] or row["inspection_result_no"]:
            continue
        if row["kind"] == "assignment":
            row["can_record"] = config.can_record(process_code)
            targets = config.assignment_targets(process_code)
            if not targets:
                continue
            permission = p.MAIN_INSPECTION if targets[0].inspection_type == "main" else p.GRIND_ISSUE
        else:
            row["can_record"] = _repair_can_record(row, bool(config.members))
            if row["repair_mode"] == "direct":
                continue
            permission = p.REPAIR_RETURN
        if permission not in actor.permissions:
            continue
        key = config.task.department_code, config.task.operation_node_code, row["process_workshop"], permission
        if key not in permitted:
            try:
                require_task_access(session, actor, config.task, permission, workshop_code=row["process_workshop"])
                permitted[key] = True
            except DomainError:
                permitted[key] = False
        if permitted[key]:
            if row["kind"] == "assignment":
                row["inspection_targets"] = [dict(qc_task_id=t.qc_task_id, inspection_type=t.inspection_type,
                                                  qc_node_code=t.qc_node_code, workshop_code=t.workshop_code)
                                             for t in targets]
            else:
                repairs[row["no"]] = row
    _attach_recheck_targets(session, repairs)


def _attach_recheck_targets(session, repairs):
    if repairs:
        query = select(
            Repair.no, Inspection.qc_task_id, Inspection.inspection_type, Inspection.qc_node_code,
            Inspection.inspection_workshop_code.label("workshop_code"),
        ).join_from(Repair, InspectionResult, InspectionResult.no == Repair.source_inspection_result_no).join(
            Inspection, Inspection.no == InspectionResult.inspection_no,
        ).where(Repair.no.in_(repairs))
        for item in session.execute(query).mappings():
            target = dict(item)
            repairs[target.pop("no")]["inspection_targets"] = [target]


def list_dispatch_executions(session, actor, *, worker_code, balance_id, pending, cursor, page_number, limit, configuration=None):
    _require_dispatch_reader(actor)
    if (worker_code is None) == (balance_id is None):
        raise DomainError("execution_filter_invalid", "请选择一名工人或一行物料", status_code=422)
    jobs = _dispatch_executions(session, actor)
    labels = material_labels_projection()
    facts = task_plan_statement(
        jobs, OperationTask.operation_node_code, Stock.item_code, labels.c.item_name,
        Inspection.no.label("inspection_no"), InspectionResult.no.label("inspection_result_no"),
        Inspection.sent_at.is_not(None).label("inspection_sent"),
        func.coalesce(_repair_available(balance_id), False).label("can_repair"),
    ).join(jobs, jobs.c.task_id == OperationTask.id).join(Stock, Stock.id == jobs.c.output_stock_id).join(labels, and_(
        labels.c.product_code == OperationTask.product_code, labels.c.finishing_code == OperationTask.finishing_code,
        labels.c.item_code == Stock.item_code,
    )).outerjoin(Inspection, Inspection.processing_record_no == jobs.c.processing_record_no).outerjoin(
        InspectionResult, InspectionResult.processing_record_no == jobs.c.processing_record_no,
    )
    if not actor.permissions.intersection((p.GRIND_ASSIGN, p.GRIND_ISSUE, p.MAIN_INSPECTION, p.GRIND_RESULT)):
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
        "inspection_sent", "inspection_result_no", "can_repair", "repair_mode", "process_workshop", "process_code",
    )))
    rows, following, total = read_list_page(session, query, ("created_at", "kind", "no"), descending=True,
                                            page_number=page_number, cursor=cursor, limit=limit)
    _dispatch_targets(session, actor, rows, configuration)
    if balance_id is not None:
        pending_rows = [row for row in rows if row["can_repair"]]
        if pending_rows:
            quantities = _pending_repair_quantities(session, balance_id, [r["inspection_result_no"] for r in pending_rows])
            for row in pending_rows:
                row["repair_quantity"] = quantities.get(row["inspection_result_no"])
                row["can_repair"] = bool(row["repair_quantity"])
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


def _active_repairs(session, actor, tickets):
    # 同一余额可同时承载多张返修单。按当前持料流水或复检在单流水分开，避免重复计算整行余额。
    source = StockSourceBalance
    held = select(
        source.stock_in_operation_id.label("balance_id"), OperationLedgerLine.ledger_no,
        source.remaining_quantity.label("quantity"),
    ).join_from(source, OperationLedgerLine, OperationLedgerLine.id == source.source_ledger_line_id).where(
        source.remaining_quantity > 0, source.stock_in_operation_id.is_not(None),
    )
    sources = held.union_all(select(tickets)).subquery()
    live = select(
        sources.c.balance_id, sources.c.ledger_no, func.sum(sources.c.quantity).label("quantity"),
    ).group_by(sources.c.balance_id, sources.c.ledger_no).subquery()
    jobs = _dispatch_executions(session, actor)
    return select(
        live.c.balance_id, live.c.quantity, jobs.c.no, jobs.c.repair_mode, jobs.c.pay_type,
        jobs.c.processing_record_no, jobs.c.process_name, jobs.c.worker_name,
        Inspection.no.label("inspection_no"), Inspection.sent_at.is_not(None).label("inspection_sent"),
    ).select_from(jobs).outerjoin(
        Inspection, Inspection.processing_record_no == jobs.c.processing_record_no,
    ).join(live, live.c.ledger_no == func.coalesce(
        Inspection.created_ledger_no, jobs.c.submission_ledger_no, jobs.c.created_ledger_no,
    )).where(jobs.c.kind == "repair").subquery()


_REPAIR_FIELDS = ("no", "repair_mode", "pay_type", "processing_record_no", "process_name",
                  "worker_name", "inspection_no", "inspection_sent")


def _attach_active_repairs(session, actor, rows):
    rechecks = {}
    for row in rows:
        job = {key: row.pop("active_" + key) for key in _REPAIR_FIELDS}
        if job["no"] is None:
            continue
        job.update(kind="repair", quantity=int(row["quantity"]), inspection_targets=[],
                   can_record=not job["inspection_no"] and _repair_can_record(job, row["process_set_id"] is not None))
        row["active_repair"] = job
        if p.REPAIR_RETURN in actor.permissions and not job["inspection_no"] and job["repair_mode"] != "direct":
            rechecks[job["no"]] = job
    _attach_recheck_targets(session, rechecks)


def _split_repair_rows(session, actor, query):
    # 余额可以合并，待返修数量和操作必须绑定到各自的检验结果。
    base = query.cte()
    pending = select(base.c.id).where(base.c.work_status == "pending_repair")
    receipts = _main_repair_receipts(pending).union_all(
        _process_repair_receipts(session, actor, pending),
    ).subquery()
    return select(
        *(col for col in base.c if col.key not in ("row_key", "quantity")),
        func.concat_ws(":", base.c.row_key, receipts.c.result_no).label("row_key"),
        func.coalesce(receipts.c.repair_quantity, base.c.quantity).label("quantity"),
        receipts.c.result_no, receipts.c.direct, receipts.c.repair_process,
        receipts.c.repair_workshop, receipts.c.repair_qc,
    ).outerjoin(receipts, and_(base.c.id == receipts.c.balance_id, base.c.work_status == "pending_repair"))


def list_dispatch_materials(session, actor, *, keyword, workshop_code, cursor, page_number, limit, repair_only=None):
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
    tickets = _dispatch_tickets(session, actor)
    awaiting_qc = select(
        tickets.c.balance_id, func.sum(tickets.c.quantity).label("quantity"),
    ).group_by(tickets.c.balance_id).subquery()
    active = _active_repairs(session, actor, tickets)
    assembly = None if repair_only else _assembly_input(actor)
    group = (*_dispatch_group_key(assembly), active.c.no)
    item = Stock.item_code
    extra = []
    if assembly is not None:
        item = case((assembly, OperationTask.item_code), else_=Stock.item_code)
        held = func.coalesce(awaiting_qc.c.quantity, balance.quantity)
        extra.append(func.json_agg(func.json_build_array(
            Stock.item_code, held, case((_idle_material(), balance.quantity), else_=0),
        )).filter(assembly).over(partition_by=group).label("assembly_inputs"))
        if keyword.strip():
            child = material_labels_projection()
            match = select(child.c.item_code).where(
                child.c.product_code == Stock.product_code, child.c.finishing_code == Stock.finishing_code,
                child.c.item_code == Stock.item_code,
                or_(child.c.item_code.icontains(keyword.strip(), autoescape=True),
                    child.c.item_name.icontains(keyword.strip(), autoescape=True)),
            ).correlate(Stock).exists()
            extra.append(func.bool_or(and_(assembly, match)).over(partition_by=group).label("child_match"))
    query = task_plan_statement(
        *extra,
        *(active.c[key].label("active_" + key) for key in _REPAIR_FIELDS),
        balance.id, balance.task_id, OperationTask.operation_node_code,
        func.concat_ws(":", *group).cast(String).label("row_key"),
        # 同组只有一条无人持有的空闲余额，继续派工必须使用这条余额的 ID。
        func.coalesce(
            func.min(balance.id).filter(_idle_material()).over(partition_by=group),
            func.min(balance.id).over(partition_by=group),
        ).label("group_id"),
        func.bool_or(_in_execution()).over(partition_by=group).label("has_executions"),
        case((_idle_material(), balance.quantity), else_=0).label("idle_quantity"),
        case((func.count().over(partition_by=group) == 1, workers.c.name)).label("worker_name"),
        Stock.product_code, Stock.finishing_code, Stock.version, item.label("item_code"), labels.c.item_name, labels.c.product_name,
        case((balance.work_status == "pending_transfer", "processing"), else_=balance.work_status).label("work_status"),
        balance.quality_status,
        func.sum(func.coalesce(active.c.quantity, awaiting_qc.c.quantity, balance.quantity)).over(partition_by=group).label("quantity"),
        balance.progress_id, OperationTask.process_set_id,
        and_(_idle_material(), unfinished, ~processing_done).label("ready"),
        ready_for_main.label("ready_for_main"),
    ).join(balance, balance.task_id == OperationTask.id).outerjoin(
        awaiting_qc, awaiting_qc.c.balance_id == balance.id,
    ).outerjoin(
        active, and_(repair_only is not False, active.c.balance_id == balance.id, balance.quality_status == "repair",
                     _in_execution()),
    ).outerjoin(
        workers, workers.c.code == balance.processing_worker_code,
    ).join(Stock, Stock.id == balance.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.finishing_code == Stock.finishing_code, labels.c.item_code == item,
    )).where(
        OperationTask.department_code == actor.department_code, OperationTask.operation_node_code.in_(nodes),
        balance.department_code == actor.department_code,
        or_(and_(balance.quantity > 0, operation_stock_visibility(session, actor)), awaiting_qc.c.quantity > 0),
    )
    if repair_only is not None:
        query = query.where(balance.quality_status == "repair" if repair_only else balance.quality_status != "repair")
    if p.GRIND_ASSIGN not in actor.permissions:
        statuses = []
        if actor.permissions.intersection((p.REPAIR_ASSIGN, p.STAMP_REINSPECT)):
            statuses.append("pending_repair")
        if actor.permissions.intersection((p.GRIND_ISSUE, p.MAIN_INSPECTION, p.GRIND_RESULT, p.REPAIR_RETURN, p.REPAIR_RESULT)):
            statuses.extend(("processing", "pending_transfer", "pending_inspection"))
        query = query.where(or_(balance.work_status.in_(statuses), ready_for_main))
    if p.MATERIAL_VIEW not in actor.permissions or workshop_code is not None:
        query = query.where(_idle_material())
    facts = query.subquery()
    dispatch_ready = and_(facts.c.ready, facts.c.status == "published")
    selectable = and_(dispatch_ready, facts.c.frozen.is_(False))
    query = select(
        *([facts.c.assembly_inputs] if assembly is not None else []),
        *(facts.c["active_" + key] for key in _REPAIR_FIELDS),
        facts.c.id, facts.c.row_key, facts.c.task_id, facts.c.operation_node_code, facts.c.plan_no, facts.c.product_code,
        facts.c.finishing_code, facts.c.version, facts.c.item_code, facts.c.item_name, facts.c.product_name,
        facts.c.work_status, facts.c.quality_status, facts.c.quantity, facts.c.has_executions,
        case((selectable, facts.c.idle_quantity), else_=0).label("dispatchable_quantity"),
        case((facts.c.ready_for_main, facts.c.idle_quantity), else_=0).label("inspectable_quantity"),
        facts.c.progress_id, facts.c.process_set_id, facts.c.ready_for_main,
        facts.c.worker_name, facts.c.status, facts.c.frozen, selectable.label("selectable"),
        dispatch_ready.label("dispatch_ready"),
    ).where(facts.c.id == facts.c.group_id)
    if p.MATERIAL_VIEW not in actor.permissions or workshop_code is not None:
        query = query.where(selectable)
    if keyword.strip():
        query = query.where(or_(facts.c.child_match if assembly is not None else False, *(field.icontains(keyword.strip(), autoescape=True) for field in (
            facts.c.plan_no, facts.c.product_code, facts.c.item_code, facts.c.item_name,
        ))))
    if repair_only is not False:
        query = _split_repair_rows(session, actor, query)
    rows, following, total = read_list_page(session, query, ("row_key",), page_number=page_number, cursor=cursor, limit=limit)
    if rows:
        if assembly is not None:
            _attach_components(session, rows)
        _attach_active_repairs(session, actor, rows)
        _attach_progress(session, rows, members)
    return {"data": rows, "total": total, "next_cursor": following}


def _attach_components(session, rows):
    groups = [(row, row.pop("assembly_inputs")) for row in rows]
    keys = {(row["product_code"], row["finishing_code"], row["item_code"]) for row, inputs in groups if inputs}
    if not keys:
        return
    boms = assembly_components(session, keys)
    for row, inputs in groups:
        if not inputs:
            continue
        target = row["item_code"]
        parts = {code: dict(item_code=code, item_name=name, unit_usage=usage, quantity=0, available=0)
                 for code, name, usage in boms[row["product_code"], row["finishing_code"], target]}
        converted = 0
        for code, quantity, idle in inputs:
            if code == target:
                converted += quantity
            else:
                parts[code]["quantity"] += quantity
                parts[code]["available"] += idle
        row["components"] = list(parts.values()) if any(part["quantity"] for part in parts.values()) else []
        row["quantity"] = converted + min((part["quantity"] // part["unit_usage"] for part in parts.values()), default=0)
        kits = min((part["available"] // part["unit_usage"] for part in parts.values()), default=0)
        row["dispatchable_quantity"] = kits if row["selectable"] else 0
        row["selectable"] = row["dispatchable_quantity"] > 0


def _attach_progress(session, rows, members):
    progress, required = {}, {}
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
    for row in rows:
        number = row.pop("result_no", None)
        process = row.pop("repair_process", None)
        workshop = row.pop("repair_workshop", None)
        direct = row.pop("direct", False)
        qc = row.pop("repair_qc", None)
        result = {"result_no": number, "quantity": int(row["quantity"])}
        repairs = {number: result["quantity"]} if number and process is None else {}
        passed = progress.get(row.pop("progress_id"), set())
        route = required.get(row.pop("process_set_id"), [])
        remaining = [code for code in route if code not in passed]
        completed = [code for code in route if code in passed] + sorted(passed.difference(route))
        row.update(completed_processes=completed, remaining_processes=remaining,
                   process_names={code: names[code] for code in completed + remaining},
                   process_repairs=[dict(result, process_name=process, process_workshop=workshop)]
                   if process is not None else [],
                   stamp_returns=[dict(result, qc_node_code=qc)] if direct else [],
                   main_repair_results=list(repairs), main_repair_quantities=repairs)


def _main_repair_receipts(balance_ids):
    returned = _repair_receipts().subquery()
    return select(
        StockSourceBalance.stock_in_operation_id.label("balance_id"), InspectionResult.no.label("result_no"),
        inspection_action("stamp_output", "stamp_reinspect").label("direct"),
        func.sum(StockSourceBalance.remaining_quantity).label("repair_quantity"),
        literal(None).cast(String).label("repair_process"), literal(None).cast(String).label("repair_workshop"),
        Inspection.qc_node_code.label("repair_qc"),
    ).select_from(StockSourceBalance).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).join(returned, returned.c.received_ledger_no == OperationLedgerLine.ledger_no).join(
        InspectionResult, InspectionResult.no == returned.c.number,
    ).join(
        Inspection, Inspection.no == InspectionResult.inspection_no,
    ).where(
        StockSourceBalance.stock_in_operation_id.in_(balance_ids), StockSourceBalance.remaining_quantity > 0,
        Inspection.inspection_type.in_(("main", "freeze")),
    ).group_by(StockSourceBalance.stock_in_operation_id, InspectionResult.no, Inspection.created_ledger_no, Inspection.qc_node_code)


def _process_repair_receipts(session, actor, balance_ids):
    jobs = _dispatch_executions(session, actor)
    returned = _repair_receipts().subquery()
    sources = _repair_source_quantities(balance_ids)
    return select(
        sources.c.balance_id, InspectionResult.no, literal(False), func.sum(sources.c.quantity),
        jobs.c.process_name, jobs.c.process_workshop, literal(None).cast(String),
    ).select_from(jobs).join(
        InspectionResult, InspectionResult.processing_record_no == jobs.c.processing_record_no,
    ).outerjoin(Inspection, Inspection.no == InspectionResult.inspection_no).outerjoin(
        returned, returned.c.number == InspectionResult.no,
    ).join(sources, sources.c.ledger_no == func.coalesce(
        returned.c.received_ledger_no, InspectionResult.created_ledger_no,
    )).where(_repair_available(None)).group_by(
        sources.c.balance_id, InspectionResult.no, jobs.c.process_name, jobs.c.process_workshop,
    )


def dispatch_source_options(session, actor, config, process_code, *, after_id, limit, balance_id=None):
    task = config.task
    require_task_access(session, actor, task, p.GRIND_ASSIGN)
    fixed = None
    if task.department_code == "outsource":
        fixed = active_outsource_process(session, config.outsource_process)
        if process_code is None:
            process_code = fixed["code"]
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
        "progress_id": row.progress_id, "quantity": row.quantity,
    } for row, code in records[:limit]],
            "next_cursor": records[limit - 1][0].id if len(records) > limit else None,
            "converts_components": bool(components), "outsource_process": fixed}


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


def _staff_name(staff, code):
    return select(staff.c.name).where(staff.c.code == code).scalar_subquery() if code else literal(None)


def repair_source_options(session, actor, result_no):
    execution, = result_executions(session, [result_no])
    assignment, task = execution.assignment, execution.task
    worker_name = process_name = fixed = group_code = None
    if assignment:
        require_assignment_access(session, actor, task, assignment, p.REPAIR_ASSIGN)
        processes = staff_labels_projection("processes")
        worker_name, process_name, group_code = session.execute(select(
            _staff_name(staff_labels_projection("workers"), assignment.worker_code),
            processes.c.name, processes.c.group_code,
        ).where(processes.c.code == assignment.process_code)).one()
    else:
        require_task_access(session, actor, task, p.REPAIR_ASSIGN)
        if task.department_code == "outsource":
            fixed = active_outsource_process(session, outsource_process_for_node(task.route_id, task.node_code))
    return {
        "outsource_process": fixed,
        "data": _source_rows(session, repair_receipt_sources(session, execution.result)),
        "replacement_options": replacement_options(session, task),
        "original_process_group_code": group_code,
        "original_worker_code": assignment.worker_code if assignment else None,
        "original_worker_name": worker_name, "original_process_name": process_name,
    }


def read_result(session, actor, result_no):
    if actor.department_code == "qc":
        p.require_grant(actor.permissions, p.QC_HISTORY)
    execution, = result_executions(session, [result_no])
    binding, result, inspection = execution.binding, execution.result, execution.inspection
    require_execution_reader(session, actor, binding)
    job = execution.repair or execution.assignment
    workers = staff_labels_projection("workers")
    processes = staff_labels_projection("processes")
    details = session.execute(select(
        _staff_name(workers, job.worker_code if job else None),
        _staff_name(processes, job.process_code if job else None),
        _staff_name(workers, execution.quality.inspector_worker_code if execution.quality else None),
        select(Inspection.no).where(
            Inspection.no == result.inspection_no, inspection_action("stamp_reinspect"),
        ).exists(),
    )).one()
    worker_name, process_name, inspector_name, stamp_recheck = details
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
        "actual_work_hours": execution.record.actual_work_hours if execution.record else None,
        "created_at": business_iso(result.created_at),
        "worker_name": worker_name, "process_name": process_name,
        "inspector_name": inspector_name, "inspection_no": result.inspection_no,
        "inspection_type": inspection.inspection_type if inspection else None,
        "qc_node_code": inspection.qc_node_code if inspection else None,
        "is_reinspection": bool(inspection and (binding.repair_no or stamp_recheck)),
        "submitted_quantity": inspection.quantity if inspection else None,
        "received_quantity": inspection.received_quantity if inspection else None,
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
        MaterialMove.move_type == "return_transfer", *_transfer_scope(session, actor),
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
            func.coalesce(move_received_quantity(), MaterialMoveLine.quantity),
        ).select_from(MaterialMoveLine).join(MaterialMove, MaterialMove.no == MaterialMoveLine.move_no).join(
            InspectionResult, InspectionResult.no == MaterialMoveLine.inspection_result_no,
        ).outerjoin(ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no).where(
            MaterialMoveLine.move_no.in_([head.no for head in heads]),
        ))
        for number, result_no, kind, task_id, assignment_no, repair_no, quantity in references:
            detail = details.setdefault(number, {
                "inspection_result_no": result_no, "result_type": kind, "task_id": task_id,
                "assignment_no": assignment_no, "repair_no": repair_no, "quantity": 0,
            })
            if detail["inspection_result_no"] != result_no:
                raise DomainError("qc_transfer_result_ambiguous", "回料单关联了多个质检结果")
            if detail["result_type"] != kind:
                detail["result_type"] = "mixed"
            detail["quantity"] += quantity
    return {"data": [{"no": head.no, "move_type": head.move_type,
                      "from_department_code": head.from_department_code, "to_department_code": head.to_department_code,
                      "created_at": business_iso(head.created_at),
                      "received_at": business_iso(head.received_at) if head.received_at else None,
                      **details[head.no]} for head in heads], "total": total, "next_before_no": following}
