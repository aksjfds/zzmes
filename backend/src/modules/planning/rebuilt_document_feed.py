"""Read original business documents together without creating an intermediate document."""

from sqlalchemy import case, func, literal, select, union_all

from modules.planning.persistence_rebuilt_execution import Inspection, OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove, MaterialMoveLine, StockInDocument, StockInDocumentItem, StockInOperation,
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
        StockInDocumentItem, OperationLedgerLine, OperationLedgerLine.receipt_item_id == StockInDocumentItem.id,
    ).where(
        StockInDocumentItem.move_line_id == MaterialMoveLine.id,
        OperationLedgerLine.ledger_no == MaterialMove.received_ledger_no,
    ).correlate(MaterialMove, MaterialMoveLine).scalar_subquery()
    return case((MaterialMove.received_at.is_not(None), MaterialMoveLine.quantity - func.coalesce(lost, 0)))


def returned_quantity(result_no, kind):
    return select(func.sum(move_received_quantity())).select_from(MaterialMoveLine).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).where(MaterialMoveLine.inspection_result_no == result_no, MaterialMoveLine.result_type == kind,
            MaterialMove.move_type == "return_transfer", MaterialMove.received_at.is_not(None)
            ).correlate_except(MaterialMove, MaterialMoveLine).scalar_subquery()


def active_document_items():
    """Only balances and their original shares determine quantities on pending documents."""
    balance, item = StockInDocument, StockInDocumentItem
    line, origin = MaterialMoveLine, OperationLedgerLine
    return select(
        balance.id.label("balance_id"), balance.quantity.label("balance_quantity"), balance.stock_id,
        item.id.label("position_id"), item.quantity.label("document_quantity"),
        func.coalesce(line.move_no, item.inspection_no).label("move_no"),
        func.coalesce(line.target_stock_id, balance.stock_id).label("target_stock_id"),
        origin.stock_in_operation_id.label("source_stock_in_operation_id"),
        origin.stock_in_warehouse_id.label("source_stock_in_warehouse_id"),
        func.coalesce(line.target_task_id, Inspection.qc_task_id).label("target_task_id"),
        line.target_warehouse_code, line.target_progress_id,
    ).select_from(balance).join(item, item.stock_in_document_id == balance.id).join(
        origin, origin.id == item.source_ledger_line_id,
    ).outerjoin(
        line, line.id == item.move_line_id,
    ).outerjoin(Inspection, Inspection.no == item.inspection_no).where(balance.quantity > 0).subquery()


def document_lines():
    line, item = MaterialMoveLine, StockInDocumentItem
    moves = select(
        line.id, line.move_no, line.line_no, line.stock_id, line.target_stock_id,
        line.source_stock_in_operation_id, line.source_stock_in_warehouse_id, line.target_task_id,
        line.target_warehouse_code, line.target_progress_id, line.quantity, line.request_item_id,
        line.inspection_result_no, line.result_type,
    )
    # Inspection shares stay linked to their original production position.
    inspections = select(
        item.id, Inspection.no, func.row_number().over(partition_by=Inspection.no, order_by=item.id),
        Inspection.stock_id, Inspection.stock_id, StockInOperation.id, literal(None), Inspection.qc_task_id,
        literal(None), StockInOperation.progress_id, item.quantity, literal(None), literal(None), literal(None),
    ).select_from(item).join(Inspection, Inspection.no == item.inspection_no).join(
        OperationLedgerLine, OperationLedgerLine.id == item.source_ledger_line_id,
    ).join(StockInOperation, StockInOperation.id == OperationLedgerLine.stock_in_operation_id)
    moves = moves.join_from(line, MaterialMove, MaterialMove.no == line.move_no).add_columns(
        move_received_quantity().label("received_quantity"),
    )
    receipt = OperationLedgerLine.__table__.alias("receipt_loss")
    inspections = inspections.outerjoin(
        receipt, (receipt.c.receipt_item_id == item.id) & (receipt.c.ledger_no == Inspection.received_ledger_no),
    ).add_columns(case((Inspection.received_at.is_not(None), item.quantity - func.coalesce(receipt.c.receipt_lost_quantity, 0))))
    return union_all(moves, inspections).subquery()
