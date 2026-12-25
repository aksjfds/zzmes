"""One compensating transaction per original operation. Never cascade."""

from domain import permissions as p
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import defer

from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.rebuilt_manual_stock import warehouse_credit_lines
from modules.planning.rebuilt_purchase_facts import purchase_lines
from modules.planning.persistence_rebuilt_execution import Inspection, OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove, MaterialMoveLine, MaterialRequestItem, SalesShipmentLine, Stock, StockInWarehouse,
)
from modules.planning.rebuilt_document_stock import restore_legacy_document
from modules.planning.rebuilt_document_send import document_quantity, lock_pending_document
from modules.planning.rebuilt_handoff_queries import document_actions, document_sides
from modules.planning.rebuilt_stamp_input import stamp_input_lines
from modules.planning.persistence_rebuilt_ledger import OperationLedger, OperationReversal
from modules.planning.rebuilt_ledger_feed import ledger_query
from modules.planning.rebuilt_progress_facts import dispatch_facts
from modules.planning.rebuilt_reversal_rules import mark_reversed, validate_page_reversals, validate_reversal
from modules.planning.rebuilt_reverse_posting import reversible_postings, validate_reverse_posting


def _original(session, actor, number, *, lock):
    visible = ledger_query(session, actor).where(OperationLedger.no == number)
    if not session.execute(visible).first():
        raise DomainError("operation_not_found", "流水不存在、已撤回或无权查看", status_code=404)
    ledger = session.scalar(select(OperationLedger).options(defer(OperationLedger.result_payload))
                            .where(OperationLedger.no == number))
    if ledger.action_kind == "operation_reverse" or session.get(OperationReversal, number):
        raise DomainError("already_reversed", "已撤回或属于撤回流水，不能再次撤回", status_code=409)
    validate_reversal(session, actor, ledger, lock=lock)
    return ledger


def _document_summary(session, ledger):
    if ledger.record_kind in {"stamp_input", "purchase_receipt"}:
        lines = purchase_lines() if ledger.record_kind == "purchase_receipt" else stamp_input_lines()
        task = OperationTask
        labels = material_labels_projection()
        query = select(labels.c.item_name, lines.c.quantity_delta.label("quantity")).join_from(
            task, lines, lines.c.task_id == task.id,
        ).join(labels, and_(
            labels.c.product_code == task.product_code, labels.c.version == task.version, labels.c.item_code == task.item_code,
        )).where(lines.c.ledger_no == ledger.no)
        return dict(session.execute(query).mappings().one())
    if ledger.record_kind in {"manual_stock", "warehouse_transfer"}:
        credit = warehouse_credit_lines("manual_stock", "warehouse_transfer").c
        query = select(credit.stock_id, credit.quantity_delta.label("quantity")).where(credit.ledger_no == ledger.no)
    elif ledger.record_kind == "material_move":
        line = MaterialMoveLine
        query = select(line.stock_id, line.quantity).where(line.move_no == ledger.record_no)
    else:
        line, number = {
            "material_request": (MaterialRequestItem, MaterialRequestItem.request_no),
            "sales_shipment": (SalesShipmentLine, SalesShipmentLine.shipment_no),
        }[ledger.record_kind]
        query = select(StockInWarehouse.stock_id, line.quantity).join_from(
            line, StockInWarehouse, line.stock_in_warehouse_id == StockInWarehouse.id,
        ).where(number == ledger.record_no)
    items = query.subquery()
    labels = material_labels_projection()
    totals = select(
        func.count(func.distinct(items.c.stock_id)), func.min(func.coalesce(labels.c.item_name, Stock.item_code)),
        func.sum(items.c.quantity),
    ).select_from(items).join(Stock, Stock.id == items.c.stock_id).outerjoin(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    ))
    count, name, quantity = session.execute(totals).one()
    return {"item_name": name if count == 1 else f"{count} 种物料", "quantity": quantity}


def _execution_summary(session, ledger):
    jobs = dispatch_facts()
    fields = {
        "assignment": jobs.c.record_no, "repair": jobs.c.record_no, "processing_record": jobs.c.processing_record_no,
        "inspection": jobs.c.inspection_no, "inspection_result": jobs.c.inspection_result_no,
        "quality_assignment": jobs.c.quality_assignment_no,
    }
    if ledger.record_kind not in fields:
        return _document_summary(session, ledger)
    labels = material_labels_projection()
    workers = staff_labels_projection("workers")
    processes = staff_labels_projection("processes")
    task = OperationTask
    quantity = jobs.c.quantity
    if ledger.action_kind in {"inspection_receive", "quality_assignment_create", "inspection_result_record"}:
        quantity = jobs.c.inspection_received_quantity
    query = select(
        labels.c.item_name, quantity.label("quantity"), workers.c.name.label("worker_name"), processes.c.name.label("process_name"),
    ).select_from(task).join(jobs, jobs.c.task_id == task.id).join(Stock, Stock.id == jobs.c.output_stock_id).join(labels, and_(
        labels.c.product_code == task.product_code, labels.c.version == task.version, labels.c.item_code == Stock.item_code,
    )).outerjoin(workers, workers.c.code == jobs.c.worker_code).outerjoin(
        processes, processes.c.code == jobs.c.process_code,
    ).where(fields[ledger.record_kind] == ledger.record_no)
    return dict(session.execute(query).mappings().first() or {})


def reversible_operations(session, actor, rows):
    if actor.actor_role not in {"business", "production"}:
        return set()
    candidates = {row["no"] for row in rows if not row.get("reversal_ledger_no")
                  and not row.get("reversal_blocked_reason")
                  and row["action_kind"] not in {"order_create", "document_send", "operation_reverse", "sales_shipment_dispatch"}
                  and not row["action_kind"].startswith("plan_")
                  and p.may_reverse(actor, row["actor_id"])}
    if not candidates:
        return set()
    # These downstream documents block reversal even when they have no stock consumption.
    ledger = OperationLedger
    issued = select(MaterialMove.no).where(MaterialMove.request_no == ledger.record_no).exists()
    received = select(MaterialMove.no).where(
        MaterialMove.no == ledger.record_no, MaterialMove.received_at.is_not(None),
    ).exists()
    query = select(ledger).options(defer(ledger.result_payload)).where(
        ledger.no.in_(candidates),
        or_(ledger.action_kind != "material_request_create", ~issued),
        or_(ledger.record_kind != "material_move",
            ledger.action_kind.in_(("material_move_receive", "qc_direct_transfer_receive")), ~received),
    )
    eligible = set(validate_page_reversals(session, actor, session.scalars(query)))
    return reversible_postings(session, eligible)


def preview_reversal(session, actor, original_no):
    try:
        ledger = _original(session, actor, original_no, lock=False)
        validate_reverse_posting(session, original_no)
    except DomainError as error:
        return {"blocked_reason": error.message}
    return {"blocked_reason": None, **_execution_summary(session, ledger)}


def reverse_operation(session, journal, actor, original_no, reason):
    ledger = _original(session, actor, original_no, lock=True)
    return _compensate(session, journal, actor, ledger, reason)


def cancel_document(session, journal, actor, number, reason):
    head, document = lock_pending_document(session, actor, number)
    sides = document_sides(session, actor, [head])
    _, allowed = document_actions(actor, head, **sides.get(head.no, {'receiver_scope': False}))
    if not allowed:
        raise DomainError("document_cancel_denied", "无权取消该单据", status_code=403)
    ledger = session.get(OperationLedger, head.created_ledger_no)
    if ledger.record_no != number or ledger.record_kind != ("inspection" if isinstance(document, Inspection) else "material_move"):
        raise DomainError("document_source_invalid", "单据与开单流水不一致", status_code=409)
    quantity = document_quantity(session, document)
    _compensate(session, journal, actor, ledger, reason)
    return {"data": {"record_kind": ledger.record_kind, "record_no": number, "quantity": int(quantity), "state": "cancelled"}}


def _compensate(session, journal, actor, ledger, reason):
    original_no = ledger.no
    journal.record(ledger.record_kind, ledger.record_no)
    session.add(OperationReversal(
        original_ledger_no=original_no, reversal_ledger_no=journal.no, operator_id=actor.actor_id,
        reversed_at=journal.operated_at, reason=reason,
    ))
    session.flush()
    journal.reverse(original_no)
    mark_reversed(session, ledger, journal.no)
    if ledger.action_kind in {"inspection_receive", "qc_direct_transfer_receive", "material_move_receive"}:
        model = Inspection if ledger.record_kind == "inspection" else MaterialMove
        restore_legacy_document(session, session.get(model, ledger.record_no, populate_existing=True))
    return {"original_ledger_no": original_no, "reversal_ledger_no": journal.no}
