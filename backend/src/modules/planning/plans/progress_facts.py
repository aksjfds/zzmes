"""Read each dispatch/result once, independently of its source and output cardinalities."""

from collections import defaultdict

from sqlalchemy import and_, func, literal, or_, select, union_all
from sqlalchemy.orm import aliased

from modules.planning.execution.facts import inspection_action
from modules.planning.purchasing.purchase_facts import active_purchases, purchase_totals
from modules.planning.handoffs.feed import document_headers, document_lines, move_received_quantity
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
    StockInOperation,
    StockInWarehouse,
    StockProgress,
    StockProgressOperation,
)
from modules.planning.ledger.persistence import OperationLedgerLine

METRICS = (
    "assigned_quantity", "repair_quantity", "processing_quantity", "sent_quantity", "inspection_received_quantity",
    "result_quantity", "recheck_quantity", "passed_quantity", "repair_result_quantity", "scrap_quantity",
    "lost_quantity", "completed_quantity",
)


def dispatch_facts():
    def statement(root):
        # Initial main inspections can combine outputs and have no execution of their own.
        main = root is Inspection
        result = select(
            literal(root.__tablename__).label("record_kind"), root.no.label("record_no"),
            (root.no if root is Assignment else getattr(root, "assignment_no", literal(None))).label("assignment_no"),
            root.task_id, (root.stock_id if main else root.output_stock_id).label("output_stock_id"),
            getattr(root, "process_code", literal(None)).label("process_code"),
            getattr(root, "worker_code", literal(None)).label("worker_code"), root.quantity, root.created_at,
            (literal(None) if main else ProcessingRecord.no).label("processing_record_no"),
            (literal(None) if main else ProcessingRecord.actual_work_hours).label("actual_work_hours"),
            (inspection_action("stamp_reinspect") if main else literal(root is Repair)).label("is_recheck"),
            Inspection.no.label("inspection_no"), Inspection.qc_task_id, Inspection.inspection_type, Inspection.qc_node_code,
            Inspection.inspection_workshop_code,
            Inspection.created_at.label("inspection_created_at"),
            QualityAssignment.no.label("quality_assignment_no"), QualityAssignment.inspector_worker_code,
            QualityAssignment.created_at.label("quality_assigned_at"),
            InspectionResult.no.label("inspection_result_no"), InspectionResult.created_at.label("result_at"),
            InspectionResult.created_ledger_no.label("result_ledger_no"),
            Inspection.received_at.label("inspection_received_at"),
            Inspection.received_quantity.label("inspection_received_quantity"),
            *(func.coalesce(getattr(InspectionResult, f"{kind}_quantity"), 0).label(f"{kind}_quantity")
              for kind in ("passed", "repair", "scrap", "lost")),
        ).select_from(root)
        if main:
            result = result.where(Inspection.inspection_type.in_(("main", "freeze")), Inspection.processing_record_no.is_(None))
            result_link = InspectionResult.inspection_no == Inspection.no
        else:
            match = (ProcessingRecord.repair_no == Repair.no if root is Repair else
                     and_(ProcessingRecord.assignment_no == Assignment.no, ProcessingRecord.repair_no.is_(None)))
            result = result.outerjoin(ProcessingRecord, match).outerjoin(
                Inspection, Inspection.processing_record_no == ProcessingRecord.no,
            )
            result_link = ProcessingRecord.no == InspectionResult.processing_record_no
        return result.outerjoin(
            QualityAssignment, QualityAssignment.inspection_no == Inspection.no,
        ).outerjoin(InspectionResult, result_link)
    return union_all(statement(Assignment), statement(Repair), statement(Inspection)).subquery()


def _completed_nodes(task_ids, *, quality):
    task = aliased(OperationTask)
    query = select(literal(int(quality)).label("priority"), task.id.label("task_id"),
                   func.sum(OperationLedgerLine.quantity_delta).label("done")).select_from(InspectionResultOutput).join(
        InspectionResult, InspectionResult.no == InspectionResultOutput.inspection_result_no,
    )
    if quality:
        query = query.join(Inspection, Inspection.no == InspectionResult.inspection_no).join(
            task, task.id == Inspection.qc_task_id,
        ).where(Inspection.inspection_type == "main")
    else:
        query = query.join(task, task.id == InspectionResult.task_id).outerjoin(
            Inspection, Inspection.no == InspectionResult.inspection_no,
        ).where(Inspection.inspection_type.is_distinct_from("freeze"))
    query = query.join(OperationLedgerLine, OperationLedgerLine.id == InspectionResultOutput.ledger_line_id).join(
        StockInOperation, StockInOperation.id == OperationLedgerLine.stock_in_operation_id,
    ).outerjoin(StockProgressOperation, and_(
        StockProgressOperation.progress_id == StockInOperation.progress_id,
        StockProgressOperation.node_code == task.node_code,
    )).where(
        task.id.in_(task_ids), InspectionResultOutput.result_type == "passed",
        or_(task.node_code.is_(None), StockProgressOperation.node_code.is_not(None)),
        StockInOperation.stock_id == InspectionResult.stock_id,
    ).group_by(task.id)
    return query


def task_completion_statement(task_ids):
    """Same per-task completion facts for task lists and production reports."""
    totals = purchase_totals().c
    return union_all(
        _completed_nodes(task_ids, quality=False), _completed_nodes(task_ids, quality=True),
        select(literal(2), totals.task_id, totals.accepted).where(totals.task_id.in_(task_ids)),
    )


def task_metrics(session, task_ids):
    ids = set(task_ids)
    if not ids:
        return {}
    source = dispatch_facts()
    facts = select(source).where(
        or_(source.c.task_id.in_(ids), source.c.qc_task_id.in_(ids)),
        source.c.inspection_type.is_distinct_from("freeze"),
    ).cte()
    result = {task_id: dict.fromkeys(METRICS, 0) for task_id in ids}
    actual = func.coalesce(facts.c.inspection_received_quantity, facts.c.quantity)
    columns = (
        func.sum(facts.c.quantity).filter(facts.c.record_kind == "assignment"),
        func.sum(facts.c.quantity).filter(facts.c.record_kind == "repair"),
        func.sum(facts.c.quantity).filter(facts.c.processing_record_no.is_not(None)),
        func.sum(facts.c.quantity).filter(facts.c.inspection_no.is_not(None)),
        func.sum(facts.c.inspection_received_quantity),
        func.sum(actual).filter(facts.c.inspection_result_no.is_not(None)),
        func.sum(actual).filter(and_(facts.c.is_recheck, facts.c.inspection_result_no.is_not(None))),
        *(func.sum(getattr(facts.c, f"{kind}_quantity")) for kind in ("passed", "repair", "scrap", "lost")),
    )
    production = select(literal(False), facts.c.task_id, *columns).where(
        facts.c.task_id.in_(ids),
    ).group_by(facts.c.task_id)
    quality = select(literal(True), facts.c.qc_task_id, *columns).where(
        facts.c.qc_task_id.in_(ids), facts.c.qc_task_id != facts.c.task_id,
    ).group_by(facts.c.qc_task_id)
    # Preserve the precedence of QC metrics if a task appears in both groups.
    for qc, task_id, *values in sorted(session.execute(production.union_all(quality)), key=lambda row: row[0]):
        start = 3 if qc else 0
        result[task_id].update({key: int(value or 0)
                                for key, value in zip(METRICS[start:-1], values[start:], strict=True)})
    for _, task_id, quantity in sorted(session.execute(task_completion_statement(ids)), key=lambda row: row[0]):
        result[task_id]["completed_quantity"] = int(quantity)
    return result


def task_flow_quantities(session, task_ids):
    ids = set(task_ids)
    result = defaultdict(lambda: defaultdict(lambda: {"received_quantity": 0, "issued_quantity": 0, "accepted_output_quantity": 0}))
    if not ids:
        return {}
    headers, lines = document_headers(), document_lines()
    line, head = lines.c, headers.c
    incoming = select(line.target_task_id, Stock.item_code, func.sum(line.received_quantity), literal(None), literal(None)).select_from(lines).join(
        headers, head.no == line.move_no,
    ).join(Stock, Stock.id == line.target_stock_id).outerjoin(
        StockInOperation, StockInOperation.id == line.source_stock_in_operation_id,
    ).outerjoin(StockInWarehouse, StockInWarehouse.id == line.source_stock_in_warehouse_id).outerjoin(
        StockProgress, StockProgress.id == StockInWarehouse.progress_id,
    ).where(line.target_task_id.in_(ids), head.received_at.is_not(None), StockProgress.freeze_task_id.is_(None),
            or_(line.source_stock_in_warehouse_id.is_not(None), StockInOperation.task_id != line.target_task_id)
    ).group_by(line.target_task_id, Stock.item_code)
    outgoing = select(StockInOperation.task_id, Stock.item_code, literal(None), func.sum(line.quantity),
                      func.sum(line.received_quantity)).select_from(lines).join(
        headers, head.no == line.move_no,
    ).join(StockInOperation, StockInOperation.id == line.source_stock_in_operation_id).join(
        Stock, Stock.id == line.stock_id,
    ).outerjoin(StockProgress, StockProgress.id == line.target_progress_id).where(
            StockInOperation.task_id.in_(ids), StockProgress.freeze_task_id.is_(None),
            head.received_at.is_not(None),
            or_(line.target_task_id.is_(None), line.target_task_id != StockInOperation.task_id)
    ).group_by(StockInOperation.task_id, Stock.item_code)
    for task_id, item, received, issued, accepted in session.execute(incoming.union_all(outgoing)):
        if issued is None:
            result[task_id][item]["received_quantity"] = int(received)
        else:
            result[task_id][item].update(issued_quantity=int(issued), accepted_output_quantity=int(accepted or 0))
    return {task_id: [{"item_code": item, **values} for item, values in sorted(materials.items())]
            for task_id, materials in result.items()}


def warehouse_receipts(session, task_ids):
    ids = set(task_ids)
    if not ids:
        return []
    target = aliased(Stock)
    query = select(
        InspectionResult.task_id.label("source_task_id"), StockInOperation.task_id.label("qc_task_id"),
        StockProgress.entry_point_code, MaterialMoveLine.target_warehouse_code.label("warehouse_code"),
        Stock.item_code.label("source_item_code"), target.item_code.label("target_item_code"),
        func.sum(move_received_quantity()).label("quantity"),
    ).select_from(MaterialMoveLine).join(MaterialMove, MaterialMove.no == MaterialMoveLine.move_no).join(
        InspectionResult, InspectionResult.no == MaterialMoveLine.inspection_result_no,
    ).join(StockInOperation, StockInOperation.id == MaterialMoveLine.source_stock_in_operation_id).join(
        Stock, Stock.id == MaterialMoveLine.stock_id,
    ).join(target, target.id == MaterialMoveLine.target_stock_id).join(
        StockProgress, StockProgress.id == MaterialMoveLine.target_progress_id,
    ).where(
        MaterialMove.move_type == "warehouse_in", MaterialMove.received_at.is_not(None),
        MaterialMoveLine.result_type == "passed", StockProgress.freeze_task_id.is_(None),
        or_(InspectionResult.task_id.in_(ids), StockInOperation.task_id.in_(ids)),
    )
    ordinary = query.group_by(
        InspectionResult.task_id, StockInOperation.task_id, StockProgress.entry_point_code,
        MaterialMoveLine.target_warehouse_code, Stock.item_code, target.item_code,
    )
    receipts = active_purchases()
    purchases = receipts.c
    bought = select(
        OperationTask.id, literal(None), OperationTask.node_code, purchases.warehouse_code,
        OperationTask.item_code, OperationTask.item_code, func.sum(purchases.quantity_delta),
    ).select_from(OperationTask).join(
        receipts, purchases.task_id == OperationTask.id,
    ).where(purchases.task_id.in_(ids), purchases.quantity_delta > 0).group_by(
        OperationTask.id, purchases.warehouse_code,
    )
    return [dict(row) for row in session.execute(ordinary.union_all(bought)).mappings()]
