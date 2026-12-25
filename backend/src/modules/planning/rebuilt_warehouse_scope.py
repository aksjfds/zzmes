"""Warehouse grants apply to whole records, not individual lines of a document."""

from domain.production_scope import warehouse_scope
from sqlalchemy import and_, or_, select, true

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import PurchaseReceipt, StockInWarehouse, WarehouseBin
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine


def warehouse_choices(session):
    return [dict(row) for row in session.execute(select(WarehouseBin.code, WarehouseBin.name).where(
        WarehouseBin.department_code == "warehouse",
    ).order_by(WarehouseBin.code)).mappings()]


def allowed_bin(actor, column):
    codes = warehouse_scope(actor.scope)
    return true() if codes is None else column.in_(codes)


def require_bins(actor, codes):
    allowed = warehouse_scope(actor.scope)
    if allowed is not None and not allowed.issuperset(codes):
        raise DomainError("warehouse_scope_denied", "无权操作所选仓位", status_code=403)


def inventory_record_scope(actor, kind, number):
    kinds = ("manual_stock", "warehouse_transfer", "stock_adjustment")
    codes = warehouse_scope(actor.scope)
    if codes is None:
        return kind.in_((*kinds, "purchase_receipt"))
    # Both transfer bins must be in scope. Fully returned purchases have no stock posting.
    line, balance = OperationLedgerLine, StockInWarehouse
    postings = select(line.id).join_from(
        line, balance, balance.id == line.stock_in_warehouse_id,
    ).where(line.ledger_no == number).correlate_except(line, balance)
    receipt = select(PurchaseReceipt.ledger_no).where(
        PurchaseReceipt.ledger_no == number, PurchaseReceipt.warehouse_code.in_(codes),
    ).correlate_except(PurchaseReceipt)
    return or_(
        and_(kind == "purchase_receipt", receipt.exists()),
        and_(kind.in_(kinds), postings.exists(), ~postings.where(balance.warehouse_code.notin_(codes)).exists()),
    )
