"""Authorized header pages and exact task references; never load replay JSON in a list."""

from datetime import datetime, time

from domain import permissions as p
from domain.time import BUSINESS_TIMEZONE
from sqlalchemy import and_, literal, or_, select, union_all

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    Inspection,
    InspectionResult,
    OperationTask,
    ProcessingRecord,
    QualityAssignment,
    Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialHandoffLine,
    MaterialRequest,
    SalesShipmentLine,
    StockInOperation,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedger
from modules.planning.persistence_rebuilt_plans import (
    ProductionPlanItem,
    StockingPlanItem,
)
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_read_paging import read_page
from modules.planning.rebuilt_record_scope import record_visibility

HEADER_FIELDS = ("no", "action_kind", "record_kind", "record_no", "department_code", "actor_id", "operated_at")


def ledger_query(session, actor):
    p.require_grant(actor.permissions, p.LEDGER_VIEW)
    if actor.actor_role not in {"planner", "production", "business"} or actor.position == "worker":
        raise DomainError("ledger_scope_denied", "无权查看操作流水", status_code=403)
    query = select(*(getattr(OperationLedger, field) for field in HEADER_FIELDS)).where(
        record_visibility(session, actor, OperationLedger.record_kind, OperationLedger.record_no),
    )
    return query.where(OperationLedger.department_code == actor.department_code) if actor.actor_role == "production" else query


def record_tasks():
    def link(kind, number, task_id):
        return select(literal(kind).label("record_kind"), number.label("record_no"), task_id.label("task_id"))
    line = MaterialHandoffLine
    queries = [
        link("assignment", Assignment.no, Assignment.task_id),
        link("repair", Repair.no, Assignment.task_id).select_from(Repair).join(Assignment, Assignment.no == Repair.assignment_no),
        link("processing_record", ProcessingRecord.no, Assignment.task_id).select_from(ProcessingRecord).join(
            Assignment, Assignment.no == ProcessingRecord.assignment_no),
        link("processing_record", ProcessingRecord.no, Inspection.qc_task_id).select_from(ProcessingRecord).join(
            Inspection, Inspection.processing_record_no == ProcessingRecord.no),
        link("inspection", Inspection.no, Inspection.qc_task_id),
        link("inspection", Inspection.no, Assignment.task_id).select_from(Inspection).join(
            ProcessingRecord, ProcessingRecord.no == Inspection.processing_record_no,
        ).join(Assignment, Assignment.no == ProcessingRecord.assignment_no),
        link("quality_assignment", QualityAssignment.no, Inspection.qc_task_id).select_from(QualityAssignment).join(
            Inspection, Inspection.no == QualityAssignment.inspection_no),
        link("quality_assignment", QualityAssignment.no, Assignment.task_id).select_from(QualityAssignment).join(
            Inspection, Inspection.no == QualityAssignment.inspection_no,
        ).join(ProcessingRecord, ProcessingRecord.no == Inspection.processing_record_no).join(
            Assignment, Assignment.no == ProcessingRecord.assignment_no),
        link("inspection_result", InspectionResult.no, Assignment.task_id).select_from(InspectionResult).join(
            ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no,
        ).join(Assignment, Assignment.no == ProcessingRecord.assignment_no),
        link("inspection_result", InspectionResult.no, Inspection.qc_task_id).select_from(InspectionResult).join(
            Inspection, Inspection.processing_record_no == InspectionResult.processing_record_no),
        link("material_request", MaterialRequest.no, MaterialRequest.target_task_id),
        link("material_handoff", line.handoff_no, line.target_task_id).where(line.target_task_id.is_not(None)),
        link("material_handoff", line.handoff_no, StockInOperation.task_id).select_from(line).join(
            StockInOperation, StockInOperation.id == line.source_stock_in_operation_id),
        link("material_handoff", line.handoff_no, Assignment.task_id).select_from(line).join(
            InspectionResult, InspectionResult.no == line.inspection_result_no,
        ).join(ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no).join(
            Assignment, Assignment.no == ProcessingRecord.assignment_no),
    ]
    return union_all(*queries).subquery()


def _subject_match(filters):
    refs = record_tasks()
    tasks = task_plan_statement(*OperationTask.__table__.c).subquery()
    match = select(refs.c.task_id).join(tasks, tasks.c.id == refs.c.task_id).where(
        refs.c.record_kind == OperationLedger.record_kind, refs.c.record_no == OperationLedger.record_no,
    )
    for column, value in ((tasks.c.id, filters.task_id), (tasks.c.plan_type, filters.plan_type),
                           (tasks.c.plan_no, filters.plan_no), (tasks.c.product_code, filters.product_code)):
        if value is not None:
            match = match.where(column == value)
    alternatives = [match.exists()]
    if filters.task_id is None:
        for kind, model in (("production", ProductionPlanItem), ("stocking", StockingPlanItem)):
            items = select(model.id).where(model.plan_no == OperationLedger.record_no)
            if filters.product_code is not None:
                items = items.where(model.product_code == filters.product_code)
            if filters.plan_no is not None:
                items = items.where(model.plan_no == filters.plan_no)
            alternatives.append(and_(OperationLedger.record_kind == f"{kind}_plan",
                                     filters.plan_type in (None, kind), items.exists()))
        if filters.product_code is not None and filters.plan_no is None and filters.plan_type is None:
            alternatives.append(and_(OperationLedger.record_kind == "sales_shipment", select(SalesShipmentLine.id).where(
                SalesShipmentLine.shipment_no == OperationLedger.record_no,
                SalesShipmentLine.product_code == filters.product_code,
            ).exists()))
    return or_(*alternatives)


def list_department_operations(session, actor, filters):
    query = ledger_query(session, actor)
    if (actor.actor_role == "production" and filters.department_code is not None
            and filters.department_code != actor.department_code):
        raise DomainError("ledger_department_denied", "只能查看本部门流水", status_code=403)
    for column, value in ((OperationLedger.department_code, filters.department_code),
                           (OperationLedger.record_kind, filters.record_kind), (OperationLedger.record_no, filters.record_no),
                           (OperationLedger.action_kind, filters.action_kind)):
        if value is not None:
            query = query.where(column == value)
    if filters.date_from:
        query = query.where(OperationLedger.operated_at >= datetime.combine(filters.date_from, time.min, BUSINESS_TIMEZONE))
    if filters.date_to:
        query = query.where(OperationLedger.operated_at <= datetime.combine(filters.date_to, time.max, BUSINESS_TIMEZONE))
    if any(value is not None for value in (filters.task_id, filters.plan_type, filters.plan_no, filters.product_code)):
        query = query.where(_subject_match(filters))
    rows, cursor = read_page(session, query, ("operated_at", "no"), cursor=filters.cursor, limit=filters.limit, descending=True)
    return {"data": rows, "next_cursor": cursor}


def read_record_operations(session, actor, kind, number, *, cursor=None, limit=50):
    query = ledger_query(session, actor).where(OperationLedger.record_kind == kind, OperationLedger.record_no == number)
    rows, following = read_page(session, query, ("operated_at", "no"), cursor=cursor, limit=limit, descending=True)
    return {"data": rows, "next_cursor": following}
