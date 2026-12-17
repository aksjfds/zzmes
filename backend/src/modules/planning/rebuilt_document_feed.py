"""Read original business documents together without creating an intermediate document."""

from sqlalchemy import case, func, literal, select, union_all

from modules.planning.persistence_rebuilt_execution import Inspection, OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove, MaterialMoveLine, StockInOperation, StockReservation,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine


def document_headers():
    move, ticket = MaterialMove, Inspection
    return union_all(
        select(move.no, move.move_type, move.request_no, move.from_department_code, move.to_department_code,
               move.created_by, move.created_at, move.created_ledger_no, move.received_at, move.reversed_by, move.received_ledger_no,
               move.sent_at, move.sent_by, move.received_by),
        select(ticket.no, literal("inspection"), literal(None), OperationTask.department_code, literal("qc"),
               ticket.created_by, ticket.created_at, ticket.created_ledger_no, ticket.received_at, ticket.reversed_by, ticket.received_ledger_no,
               ticket.sent_at, ticket.sent_by, ticket.received_by
               ).join_from(ticket, OperationTask, OperationTask.id == ticket.task_id),
    ).subquery()


def move_received_quantity():
    lost = select(func.sum(OperationLedgerLine.receipt_lost_quantity)).join_from(
        StockReservation, OperationLedgerLine, OperationLedgerLine.reservation_id == StockReservation.id,
    ).where(
        StockReservation.move_line_id == MaterialMoveLine.id,
        OperationLedgerLine.ledger_no == MaterialMove.received_ledger_no,
    ).correlate(MaterialMove, MaterialMoveLine).scalar_subquery()
    return case((MaterialMove.received_at.is_not(None), MaterialMoveLine.quantity - func.coalesce(lost, 0)))


def returned_quantity(result_no, kind):
    return select(func.sum(move_received_quantity())).select_from(MaterialMoveLine).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).where(MaterialMoveLine.inspection_result_no == result_no, MaterialMoveLine.result_type == kind,
            MaterialMove.move_type == kind + "_transfer", MaterialMove.received_at.is_not(None)
            ).correlate_except(MaterialMove, MaterialMoveLine).scalar_subquery()


def document_lines(*, pending_only=False):
    line, hold = MaterialMoveLine, StockReservation
    moves = select(
        line.id, line.move_no, line.line_no, line.stock_id, line.target_stock_id,
        line.source_stock_in_operation_id, line.source_stock_in_warehouse_id, line.target_task_id,
        line.target_warehouse_code, line.target_progress_id, line.quantity, line.request_item_id,
        line.inspection_result_no, line.result_type,
    )
    # Inspection shares retain their original positive posting even after release.
    inspections = select(
        hold.id, Inspection.no, func.row_number().over(partition_by=Inspection.no, order_by=hold.id),
        Inspection.stock_id, Inspection.stock_id, StockInOperation.id, literal(None), Inspection.qc_task_id,
        literal(None), StockInOperation.progress_id, hold.quantity, literal(None), literal(None), literal(None),
    ).select_from(hold).join(Inspection, Inspection.no == hold.inspection_no).join(
        OperationLedgerLine, OperationLedgerLine.id == hold.source_ledger_line_id,
    ).join(StockInOperation, StockInOperation.id == OperationLedgerLine.stock_in_operation_id)
    if pending_only:
        # Use reservation IDs for a single cursor across both kinds of pending stock.
        active = select(
            hold.move_line_id, func.min(hold.id).label("id"), func.sum(hold.quantity).label("quantity"),
        ).where(hold.released_at.is_(None), hold.move_line_id.is_not(None)).group_by(hold.move_line_id).subquery()
        moves = moves.join_from(line, active, active.c.move_line_id == line.id).add_columns(
            active.c.id.label("position_id"), active.c.quantity.label("reserved_quantity"),
        )
        inspections = inspections.where(hold.released_at.is_(None)).add_columns(hold.id, hold.quantity)
    else:
        moves = moves.join_from(line, MaterialMove, MaterialMove.no == line.move_no).add_columns(
            move_received_quantity().label("received_quantity"),
        )
        release = OperationLedgerLine.__table__.alias("receipt_release")
        inspections = inspections.outerjoin(
            release, (release.c.reservation_id == hold.id) & (release.c.ledger_no == Inspection.received_ledger_no),
        ).add_columns(hold.quantity - release.c.receipt_lost_quantity)
    return union_all(moves, inspections).subquery()
