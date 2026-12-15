"""Scoped execution lists and bounded live-source choices for the new command contracts."""

from domain import permissions as p
from domain.execution_rules import require_processing_step
from domain.time import business_iso
from sqlalchemy import select

from modules.engineering.node_api import covered_workshop_codes
from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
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
    MaterialHandoff,
    MaterialHandoffLine,
    Stock,
    StockInOperation,
    StockProgressOperation,
    StockProgressProcess,
    StockSourceBalance,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_assignments import repair_receipt_sources
from modules.planning.rebuilt_execution_facts import (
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
    require_quality_result_access,
    require_task_access,
)
from modules.planning.rebuilt_record_scope import direct_transfer_visibility


def require_execution_reader(session, actor, binding, *, for_submission=False):
    assignment, repair, task = execution_rows(session, binding)
    if actor.department_code == "qc":
        if binding.inspection_no is None:
            raise DomainError("inspection_scope_denied", "本执行单尚无实际送检单", status_code=403)
        inspection = found(session, Inspection, binding.inspection_no)
        if actor.position == "worker":
            if binding.quality_assignment_no is None:
                raise DomainError("inspection_worker_unassigned", "只能查看本人实际派检单", status_code=403)
            require_quality_result_access(session, actor, binding.quality_assignment_no,
                                          p.QC_REINSPECT if repair else p.QC_INSPECT)
        else:
            p.require_grant(actor.permissions, p.QC_HISTORY, p.QC_ASSIGN, p.QC_RECEIVE)
            require_inspection_access(session, actor, inspection, None)
    else:
        permissions = (p.REPAIR_RETURN if repair else p.GRIND_ISSUE,) if for_submission else (
            p.DEPARTMENT_WORK_ORDER_VIEW, p.GRIND_ASSIGN, p.GRIND_ISSUE, p.REPAIR_RETURN,
        )
        p.require_grant(actor.permissions, *permissions)
        require_assignment_access(session, actor, task, assignment, None)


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
    return statement.where(process_column.in_(select(processes.c.code).where(processes.c.workshop_code.in_(shops))))


def list_assignments(session, actor, task_id, *, before_no=None, limit=50):
    query = _production_scope(session, actor, task_id, select(Assignment).where(Assignment.task_id == task_id),
                              Assignment.process_code)
    rows, following = _page(session, query, Assignment.no, before_no, limit)
    fields = ("no", "task_id", "process_code", "step_no", "worker_code", "output_stock_id", "quantity")
    return {"data": [{**{field: getattr(row, field) for field in fields}, "created_at": business_iso(row.created_at)}
                     for row, in rows], "next_before_no": following}


def list_repairs(session, actor, task_id, *, before_no=None, limit=50):
    query = select(Repair, Assignment).select_from(Repair).join(
        Assignment, Assignment.no == Repair.assignment_no,
    ).where(Assignment.task_id == task_id)
    query = _production_scope(session, actor, task_id, query, Assignment.process_code)
    rows, following = _page(session, query, Repair.no, before_no, limit)
    return {"data": [{
        "no": repair.no, "assignment_no": assignment.no, "task_id": task_id,
        "source_inspection_result_no": repair.source_inspection_result_no, "process_code": assignment.process_code,
        "step_no": assignment.step_no, "worker_code": repair.worker_code, "quantity": repair.quantity,
        "created_at": business_iso(repair.created_at),
    } for repair, assignment in rows], "next_before_no": following}


def _inspection_query(session, actor):
    p.require_grant(actor.permissions, p.QC_HISTORY, p.QC_ASSIGN, p.QC_RECEIVE, p.QC_INSPECT, p.QC_REINSPECT)
    if actor.actor_role != "production" or actor.department_code != "qc":
        raise DomainError("inspection_scope_denied", "只能查看本部门授权的检验单", status_code=403)
    query = select(Inspection, ProcessingRecord, Assignment, Repair, MaterialHandoff, QualityAssignment, InspectionResult).select_from(Inspection)
    query = query.join(ProcessingRecord, ProcessingRecord.no == Inspection.processing_record_no).join(
        Assignment, Assignment.no == ProcessingRecord.assignment_no,
    ).outerjoin(Repair, Repair.no == ProcessingRecord.repair_no).join(
        MaterialHandoff, MaterialHandoff.no == Inspection.handoff_no,
    ).outerjoin(QualityAssignment, QualityAssignment.inspection_no == Inspection.no).outerjoin(
        InspectionResult, InspectionResult.processing_record_no == ProcessingRecord.no,
    )
    if actor.position == "worker":
        if not actor.worker_code:
            raise DomainError("inspection_worker_unbound", "质检工人账号未绑定实际工人", status_code=403)
        query = query.where(QualityAssignment.inspector_worker_code == actor.worker_code)
    else:
        shops = covered_workshop_codes(session, actor.scope)
        query = query.where(Inspection.inspection_workshop_code.in_(shops))
    return query


def list_inspections(session, actor, *, state, before_no=None, limit=50):
    query = _inspection_query(session, actor)
    if state is not None:
        query = query.where(MaterialHandoff.received_at.is_(None) if state == "pending"
                            else MaterialHandoff.received_at.is_not(None))
    rows, following = _page(session, query, Inspection.no, before_no, limit)
    return {"data": [{
        "no": inspection.no, "processing_record_no": record.no, "assignment_no": assignment.no,
        "repair_no": repair.no if repair else None, "qc_task_id": inspection.qc_task_id,
        "qc_step_no": inspection.qc_step_no, "qc_node_code": inspection.qc_node_code,
        "inspection_workshop_code": inspection.inspection_workshop_code, "handoff_no": handoff.no,
        "quantity": (repair or assignment).quantity, "created_at": business_iso(inspection.created_at),
        "received_at": business_iso(handoff.received_at) if handoff.received_at else None,
        "quality_assignment_no": quality.no if quality else None, "inspection_result_no": result.no if result else None,
        **{f"{kind}_quantity": getattr(result, f"{kind}_quantity") if result else None
           for kind in ("passed", "repair", "scrap", "lost")},
    } for inspection, record, assignment, repair, handoff, quality, result in rows], "next_before_no": following}


def list_quality_assignments(session, actor, inspection_no, *, before_no=None, limit=50):
    query = _inspection_query(session, actor).where(Inspection.no == inspection_no, QualityAssignment.no.is_not(None))
    rows, following = _page(session, query, QualityAssignment.no, before_no, limit, root_index=5)
    return {"data": [{
        "no": quality.no, "inspection_no": inspection.no, "inspector_worker_code": quality.inspector_worker_code,
        "quantity": (repair or assignment).quantity, "created_at": business_iso(quality.created_at),
        "inspection_result_no": result.no if result else None,
    } for inspection, record, assignment, repair, handoff, quality, result in rows], "next_before_no": following}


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


def dispatch_source_options(session, actor, config, step_no, *, after_id, limit):
    task = config.task
    require_task_access(session, actor, task, p.GRIND_ASSIGN)
    process = next((row.process_code for row in config.steps if row.step_no == step_no), "")
    require_processing_step(config.steps, step_no, process)
    components = config.assembly_inputs(step_no)
    codes = {child.item_code for child in components} if components else {task.item_code}
    query = select(StockSourceBalance, StockInOperation).select_from(StockSourceBalance).join(
        StockInOperation, StockInOperation.id == StockSourceBalance.stock_in_operation_id,
    ).join(Stock, Stock.id == StockInOperation.stock_id).where(
        StockInOperation.task_id == task.id, StockInOperation.department_code == task.department_code,
        StockInOperation.work_status == "idle", StockInOperation.processing_worker_code.is_(None),
        StockInOperation.inspection_worker_code.is_(None), StockInOperation.quality_status.in_(("unclassified", "passed")),
        StockSourceBalance.remaining_quantity > StockSourceBalance.reserved_quantity,
        StockSourceBalance.remaining_quantity > 0, StockSourceBalance.source_ledger_line_id > after_id,
        Stock.item_code.in_(codes),
    )
    if task.node_code is not None:
        query = query.where(~select(StockProgressOperation.progress_id).where(
            StockProgressOperation.progress_id == StockInOperation.progress_id,
            StockProgressOperation.node_code == task.node_code,
        ).exists())
    query = query.where(~select(StockProgressProcess.id).where(
        StockProgressProcess.progress_id == StockInOperation.progress_id,
        StockProgressProcess.task_id != task.id,
    ).exists())
    for step in config.steps:
        if step_no is not None and step.step_no < step_no and step.department_code != "qc":
            query = query.where(select(StockProgressProcess.id).where(
                StockProgressProcess.progress_id == StockInOperation.progress_id,
                StockProgressProcess.task_id == task.id, StockProgressProcess.step_no == step.step_no,
                StockProgressProcess.process_code == step.process_code,
            ).exists())
    if step_no is not None:
        query = query.where(~select(StockProgressProcess.id).where(
            StockProgressProcess.progress_id == StockInOperation.progress_id,
            StockProgressProcess.step_no == step_no,
        ).exists())
    records = session.execute(query.order_by(StockSourceBalance.source_ledger_line_id).limit(limit + 1)).all()
    sources = [HeldSource(source.source_ledger_line_id, source.remaining_quantity, balance)
               for source, balance in records[:limit]]
    return {"data": _source_rows(session, sources),
            "next_cursor": sources[-1].source_ledger_line_id if len(records) > limit else None,
            "converts_components": bool(components)}


def execution_source_options(session, actor, binding, config):
    require_execution_reader(session, actor, binding)
    assignment, repair, task = execution_rows(session, binding)
    converts = not repair and bool(config.assembly_inputs(assignment.step_no))
    if actor.department_code == "qc":
        if binding.quality_assignment_no:
            quality = found(session, QualityAssignment, binding.quality_assignment_no)
            sources = live_sources(session, quality.created_ledger_no, stock_id=assignment.output_stock_id,
                                   inspector_code=quality.inspector_worker_code)
        else:
            inspection = found(session, Inspection, binding.inspection_no)
            handoff = found(session, MaterialHandoff, inspection.handoff_no)
            sources = live_sources(session, handoff.received_ledger_no or handoff.created_ledger_no,
                                   stock_id=assignment.output_stock_id)
        converts = False
    else:
        execution = repair or assignment
        sources = live_sources(session, execution.created_ledger_no, task_id=task.id, worker_code=execution.worker_code)
    return {"data": _source_rows(session, sources), "converts_components": converts}


def repair_source_options(session, actor, result_no):
    binding = discover_execution(session, result_no=result_no)
    assignment, _, task = execution_rows(session, binding)
    require_task_access(session, actor, task, p.GRIND_ASSIGN)
    result = found(session, InspectionResult, result_no)
    return {"data": _source_rows(session, repair_receipt_sources(session, result, assignment))}


def read_result(session, actor, result_no):
    binding = discover_execution(session, result_no=result_no)
    require_execution_reader(session, actor, binding)
    result = found(session, InspectionResult, result_no)
    record = found(session, ProcessingRecord, result.processing_record_no)
    outputs = session.execute(select(InspectionResultOutput, OperationLedgerLine, StockInOperation).select_from(
        InspectionResultOutput,
    ).join(
        OperationLedgerLine, OperationLedgerLine.id == InspectionResultOutput.ledger_line_id,
    ).join(StockInOperation, StockInOperation.id == OperationLedgerLine.stock_in_operation_id).where(
        InspectionResultOutput.inspection_result_no == result.no,
    ).order_by(InspectionResultOutput.id))
    return {"data": {
        "no": result.no, "assignment_no": record.assignment_no, "repair_no": record.repair_no,
        "processing_record_no": record.no, "quality_assignment_no": result.quality_assignment_no,
        "actual_work_hours": record.actual_work_hours,
        **{f"{kind}_quantity": getattr(result, f"{kind}_quantity") for kind in ("passed", "repair", "scrap", "lost")},
        "outputs": [{"result_type": output.result_type, "ledger_line_id": line.id,
                     "stock_in_operation_id": balance.id, "progress_id": balance.progress_id,
                     "quantity": line.quantity_delta} for output, line, balance in outputs],
    }}


def _transfer_scope(session, actor):
    if actor.actor_role != "production" or actor.position == "worker":
        raise DomainError("qc_transfer_reader_denied", "直接交接由生产或QC负责人员办理", status_code=403)
    p.require_grant(actor.permissions, p.HANDOFF_VIEW, p.TRANSFER_CONFIRM, p.REPAIR_RECEIVE,
                    p.QC_HISTORY, p.QC_GOOD, p.QC_REPAIR_ORIGINAL)
    return (direct_transfer_visibility(session, actor),)

def list_result_transfers(session, actor, *, state, before_no=None, limit=50):
    query = select(MaterialHandoff).where(
        MaterialHandoff.handoff_type.in_(("passed_transfer", "repair_transfer")), *_transfer_scope(session, actor),
    )
    if state is not None:
        query = query.where(MaterialHandoff.received_at.is_(None) if state == "pending"
                            else MaterialHandoff.received_at.is_not(None))
    rows, following = _page(session, query, MaterialHandoff.no, before_no, limit)
    heads = [head for head, in rows]
    details = {}
    if heads:
        references = session.execute(select(
            MaterialHandoffLine.handoff_no, MaterialHandoffLine.inspection_result_no, MaterialHandoffLine.result_type,
            Assignment.task_id, Assignment.no, ProcessingRecord.repair_no,
            InspectionResult.passed_quantity, InspectionResult.repair_quantity,
        ).select_from(MaterialHandoffLine).join(
            InspectionResult, InspectionResult.no == MaterialHandoffLine.inspection_result_no,
        ).join(ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no).join(
            Assignment, Assignment.no == ProcessingRecord.assignment_no,
        ).where(MaterialHandoffLine.handoff_no.in_([head.no for head in heads])).distinct())
        for number, result_no, kind, task_id, assignment_no, repair_no, passed, repair in references:
            if number in details:
                raise DomainError("qc_transfer_result_ambiguous", "同张直接交接关联了不同结果类别")
            details[number] = {"inspection_result_no": result_no, "result_type": kind, "task_id": task_id,
                               "assignment_no": assignment_no, "repair_no": repair_no,
                               "quantity": passed if kind == "passed" else repair}
    return {"data": [{"no": head.no, "handoff_type": head.handoff_type,
                      "from_department_code": head.from_department_code, "to_department_code": head.to_department_code,
                      "created_at": business_iso(head.created_at),
                      "received_at": business_iso(head.received_at) if head.received_at else None,
                      **details[head.no]} for head in heads], "next_before_no": following}
