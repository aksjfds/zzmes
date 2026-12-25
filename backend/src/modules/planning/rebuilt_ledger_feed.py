"""Authorized header pages and exact task references; never load replay JSON in a list."""

from datetime import datetime, time

from domain import permissions as p
from domain.time import BUSINESS_TIMEZONE
from sqlalchemy import and_, func, literal, or_, select, union_all

from modules.errors import DomainError
from modules.planning.rebuilt_manual_stock import warehouse_credit_lines
from modules.planning.rebuilt_purchase_facts import purchase_lines
from modules.planning.rebuilt_read_paging import read_list_page, read_page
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
    MaterialMove,
    MaterialMoveLine,
    MaterialRequest,
    SalesShipmentLine,
    Stock,
    StockInOperation,
)
from modules.planning.persistence_rebuilt_ledger import (
    MaterialStockConsumption, OperationLedger, OperationLedgerLine, OperationReversal,
)
from modules.planning.persistence_rebuilt_plans import (
    ProductionPlanItem,
    StockingPlanItem,
)
from modules.planning.rebuilt_ledger_materials import attach_materials, keyword_match
from modules.planning.rebuilt_ledger_routes import attach_routes
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_record_scope import record_visibility
from modules.planning.rebuilt_stamp_input import stamp_input_lines

HEADER_FIELDS = ("no", "action_kind", "record_kind", "record_no", "department_code", "actor_id", "operated_at", "receipt_note")


def ledger_query(session, actor):
    fields = [getattr(OperationLedger, field) for field in HEADER_FIELDS]
    if actor.actor_role == "business" and p.SALES_LEDGER in actor.permissions:
        query = select(*fields).where(
            OperationLedger.record_kind.in_(("sales_shipment", "customer_order")), OperationLedger.department_code.is_(None),
        )
        return query if p.SALES_LEDGER_OTHERS in actor.permissions else query.where(OperationLedger.actor_id == actor.actor_id)
    p.require_grant(actor.permissions, p.LEDGER_VIEW)
    if actor.actor_role not in {"planner", "production", "business"}:
        raise DomainError("ledger_scope_denied", "无权查看操作流水", status_code=403)
    query = select(*fields).where(
        record_visibility(session, actor, OperationLedger.record_kind, OperationLedger.record_no),
    )
    return query.where(OperationLedger.department_code == actor.department_code) if actor.actor_role == "production" else query


def record_tasks():
    def link(kind, number, task_id):
        return select(literal(kind).label("record_kind"), number.label("record_no"), task_id.label("task_id"))
    line = MaterialMoveLine
    inputs = stamp_input_lines()
    purchases = purchase_lines().c
    queries = [
        link("purchase_receipt", purchases.ledger_no, purchases.task_id),
        link("stamp_input", inputs.c.ledger_no, inputs.c.task_id),
        link("assignment", Assignment.no, Assignment.task_id),
        link("repair", Repair.no, Repair.task_id),
        link("processing_record", ProcessingRecord.no, Repair.task_id).select_from(ProcessingRecord).join(
            Repair, Repair.no == ProcessingRecord.repair_no),
        link("processing_record", ProcessingRecord.no, Assignment.task_id).select_from(ProcessingRecord).join(
            Assignment, Assignment.no == ProcessingRecord.assignment_no),
        link("processing_record", ProcessingRecord.no, Inspection.qc_task_id).select_from(ProcessingRecord).join(
            Inspection, Inspection.processing_record_no == ProcessingRecord.no),
        link("inspection", Inspection.no, Inspection.qc_task_id),
        link("inspection", Inspection.no, Inspection.task_id),
        link("quality_assignment", QualityAssignment.no, Inspection.qc_task_id).select_from(QualityAssignment).join(
            Inspection, Inspection.no == QualityAssignment.inspection_no),
        link("quality_assignment", QualityAssignment.no, Inspection.task_id).select_from(QualityAssignment).join(
            Inspection, Inspection.no == QualityAssignment.inspection_no),
        link("inspection_result", InspectionResult.no, InspectionResult.task_id),
        link("inspection_result", InspectionResult.no, Inspection.qc_task_id).select_from(InspectionResult).join(
            Inspection, Inspection.no == InspectionResult.inspection_no),
        link("material_request", MaterialRequest.no, MaterialRequest.target_task_id),
        link("material_move", line.move_no, line.target_task_id).where(line.target_task_id.is_not(None)),
        link("material_move", line.move_no, StockInOperation.task_id).select_from(line).join(
            StockInOperation, StockInOperation.id == line.source_stock_in_operation_id),
        link("material_move", line.move_no, InspectionResult.task_id).select_from(line).join(
            InspectionResult, InspectionResult.no == line.inspection_result_no),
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
            credit = warehouse_credit_lines("manual_stock", "warehouse_transfer").c
            alternatives.append(and_(OperationLedger.record_kind.in_(("manual_stock", "warehouse_transfer")), select(credit.ledger_no).join(
                Stock, Stock.id == credit.stock_id,
            ).where(credit.ledger_no == OperationLedger.record_no, Stock.product_code == filters.product_code).exists()))
            alternatives.append(and_(OperationLedger.record_kind == "sales_shipment", select(SalesShipmentLine.id).where(
                SalesShipmentLine.shipment_no == OperationLedger.record_no,
                SalesShipmentLine.product_code == filters.product_code,
            ).exists()))
    return or_(*alternatives)


def _downstream_operations(session, numbers):
    credit = OperationLedgerLine
    debit = credit.__table__.alias("debit")
    edge = MaterialStockConsumption
    query = select(credit.ledger_no, func.min(debit.c.ledger_no)).join_from(
        credit, edge, edge.source_ledger_line_id == credit.id,
    ).join(debit, debit.c.id == edge.consumer_ledger_line_id).outerjoin(
        OperationReversal, OperationReversal.original_ledger_no == debit.c.ledger_no,
    ).where(
        credit.ledger_no.in_(numbers), debit.c.ledger_no != credit.ledger_no,
        OperationReversal.original_ledger_no.is_(None),
    ).group_by(credit.ledger_no)
    return dict(session.execute(query).all())


def _standalone_operation():
    # A settled job becomes independently actionable again if its result or inspection is withdrawn.
    ledger = OperationLedger
    inspection = select(Inspection.no).where(
        Inspection.processing_record_no == ledger.record_no, Inspection.reversed_by.is_(None),
    ).exists()
    direct = select(InspectionResult.no).where(
        InspectionResult.processing_record_no == ledger.record_no, InspectionResult.inspection_no.is_(None),
        InspectionResult.reversed_by.is_(None),
    ).exists()
    return or_(ledger.action_kind != "execution_complete", ~or_(inspection, direct))


def list_department_operations(session, actor, filters, *, operator_ids=None):
    query = ledger_query(session, actor).where(_standalone_operation())
    if filters.handoff_only:
        # 合并开单与发出后，按单据实际发出流水匹配，避免将历史分步开单重复计入。
        query = query.where(or_(
            OperationLedger.action_kind.in_((
                "document_send", "inspection_receive", "material_move_receive", "qc_direct_transfer_receive",
            )),
            OperationLedger.no.in_(select(MaterialMove.sent_ledger_no).where(
                MaterialMove.sent_ledger_no == MaterialMove.created_ledger_no,
            )),
            OperationLedger.no.in_(select(Inspection.sent_ledger_no).where(
                Inspection.sent_ledger_no == Inspection.created_ledger_no,
            )),
        ))
    if operator_ids is not None:
        query = query.where(OperationLedger.actor_id.in_(operator_ids))
    if filters.move_type == "inspection":
        query = query.where(OperationLedger.record_kind == "inspection")
    elif filters.move_type:
        query = query.where(OperationLedger.record_kind == "material_move", OperationLedger.record_no.in_(
            select(MaterialMove.no).where(MaterialMove.move_type == filters.move_type)))
    if filters.keyword:
        query = query.where(keyword_match(filters.keyword))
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
    rows, cursor, total = read_list_page(session, query, ("operated_at", "no"), page_number=filters.page_number,
                                         cursor=filters.cursor, limit=filters.limit, descending=True)
    numbers = {row["no"] for row in rows}
    if numbers:
        if all(row["record_kind"] == "customer_order" for row in rows):
            for row in rows:
                row.update(materials=[], routes=[], quantity=None, move_type=None)
            return {"data": rows, "next_cursor": cursor, "total": total}
        reversal = OperationReversal
        links = {}
        for item in session.scalars(select(reversal).where(or_(
            reversal.original_ledger_no.in_(numbers), reversal.reversal_ledger_no.in_(numbers),
        ))):
            links[item.original_ledger_no] = links[item.reversal_ledger_no] = item
        consumers = _downstream_operations(session, numbers - links.keys())
        for row in rows:
            link = links.get(row["no"])
            if link:
                row.update(original_ledger_no=link.original_ledger_no, reversal_ledger_no=link.reversal_ledger_no,
                           reversal_reason=link.reason)
            elif downstream := consumers.get(row["no"]):
                row["reversal_blocked_reason"] = (
                    f"物料已被使用，请先撤回流水 {downstream}" if downstream in numbers
                    else "物料已被使用，请先撤回后续操作"
                )
        attach_materials(session, rows)
        attach_routes(session, rows)
    return {"data": rows, "total": total, "next_cursor": cursor}


def read_record_operations(session, actor, kind, number, *, cursor=None, limit=50):
    query = ledger_query(session, actor).where(OperationLedger.record_kind == kind, OperationLedger.record_no == number)
    rows, following = read_page(session, query, ("operated_at", "no"), cursor=cursor, limit=limit, descending=True)
    return {"data": rows, "next_cursor": following}
