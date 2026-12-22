"""Purchase totals are based on receipts that have not been reversed."""

from sqlalchemy import func, select

from modules.planning.persistence_rebuilt_inventory import PurchaseOrder, PurchaseReceipt
from modules.planning.persistence_rebuilt_ledger import OperationReversal


def purchase_lines():
    order, receipt = PurchaseOrder, PurchaseReceipt
    return select(
        receipt.ledger_no, order.task_id, order.no.label("purchase_no"), order.quantity,
        receipt.warehouse_code, receipt.received, receipt.accepted.label("quantity_delta"),
        receipt.returned, receipt.note,
    ).join_from(receipt, order, order.no == receipt.purchase_no).subquery()


def active_purchases():
    lines = purchase_lines()
    return select(lines).outerjoin(
        OperationReversal, OperationReversal.original_ledger_no == lines.c.ledger_no,
    ).where(OperationReversal.original_ledger_no.is_(None)).subquery()


def purchase_totals():
    lines = active_purchases().c
    return select(lines.task_id, func.sum(lines.quantity_delta).label("accepted")).group_by(lines.task_id).subquery()
