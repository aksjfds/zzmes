"""Invert one sealed batch against its actual sources, never against fungible balance totals."""

from collections import defaultdict

from domain.material_posting import MaterialLine
from sqlalchemy import select

from modules.customer_orders.rebuilt_order_api import reverse_deliveries
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import StockReservation, StockSourceBalance
from modules.planning.persistence_rebuilt_ledger import (
    MaterialStockConsumption,
    OperationLedger,
    OperationLedgerLine,
    OperationReversal,
)
from modules.planning.rebuilt_quantity_sql import update_quantities
from modules.planning.rebuilt_stock import apply_balance_updates, balance_reference, lock_posting_balances


def _conflict(message):
    raise DomainError("operation_reversal_conflict", message, status_code=409)


def _restore_sources(session, lines):
    # Internal credits consumed within the same operation cancel out here.
    physical = {line.id: -line.quantity_delta for line in lines if line.quantity_delta > 0}
    debits = {line.id: -line.quantity_delta for line in lines if line.quantity_delta < 0}
    if debits:
        for edge in session.scalars(select(MaterialStockConsumption).where(
            MaterialStockConsumption.consumer_ledger_line_id.in_(debits),
        )):
            debits[edge.consumer_ledger_line_id] -= edge.quantity
            source = edge.source_ledger_line_id
            physical[source] = physical.get(source, 0) + edge.quantity
        if any(debits.values()):
            _conflict("原流水扣料与来源份额不一致，不能撤回")
    return physical


def _source_blocker(session, source_id):
    blocker = session.execute(select(OperationLedger.record_no, OperationLedger.no).join(
        OperationLedgerLine, OperationLedgerLine.ledger_no == OperationLedger.no,
    ).join(MaterialStockConsumption, MaterialStockConsumption.consumer_ledger_line_id == OperationLedgerLine.id)
        .outerjoin(OperationReversal, OperationReversal.original_ledger_no == OperationLedger.no)
        .where(MaterialStockConsumption.source_ledger_line_id == source_id,
               OperationReversal.original_ledger_no.is_(None)).limit(1)).first()
    if blocker:
        _conflict(f"物料已被单据 {blocker.record_no} 使用，请先撤回流水 {blocker.no}")
    _conflict("该笔物料已被使用或预占，请先撤回后续操作")


def _read_reservations(session, deltas, *, preview):
    if not deltas:
        return {}
    query = select(StockReservation).where(StockReservation.id.in_(deltas)).order_by(StockReservation.id)
    if not preview:
        query = query.with_for_update(key_share=True)
    rows = {row.id: row for row in session.scalars(query.execution_options(populate_existing=True))}
    if rows.keys() != deltas.keys():
        _conflict("原交接预占记录不完整")
    for key, row in rows.items():
        if row.quantity != abs(deltas[key]) or (row.released_at is None) != (deltas[key] < 0):
            _conflict("在单物料状态已变化，请先撤回后续确认操作")
    return rows


def _validate_sources(session, physical, reserved, credits, *, preview):
    ids = physical.keys() | reserved.keys()
    if not ids:
        return
    query = select(StockSourceBalance, OperationLedgerLine.quantity_delta).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).where(StockSourceBalance.source_ledger_line_id.in_(ids)).order_by(StockSourceBalance.source_ledger_line_id)
    if not preview:
        query = query.with_for_update(of=StockSourceBalance, key_share=True)
    rows = session.execute(query.execution_options(populate_existing=True)).all()
    if len(rows) != len(ids):
        _conflict("原流水来源记录不完整")
    for source, capacity in rows:
        key = source.source_ledger_line_id
        remaining = source.remaining_quantity + physical.get(key, 0)
        held = source.reserved_quantity + reserved.get(key, 0)
        if key in credits and (remaining or held):
            _source_blocker(session, key)
        if not 0 <= held <= remaining <= capacity:
            _conflict("来源数量与原流水不符，不能撤回")


def _inverse_line(line, ledger_no):
    return OperationLedgerLine(
        ledger_no=ledger_no, line_no=line.line_no,
        stock_in_operation_id=line.stock_in_operation_id,
        stock_in_warehouse_id=line.stock_in_warehouse_id,
        stock_in_transit_id=line.stock_in_transit_id,
        reservation_id=line.reservation_id, order_item_id=line.order_item_id,
        quantity_delta=-line.quantity_delta, reserved_quantity_delta=-line.reserved_quantity_delta,
        delivered_quantity_delta=-line.delivered_quantity_delta,
    )


def validate_reverse_posting(session, original_no):
    reverse_posting(session, original_no, ledger_no=None, operated_at=None)


def reverse_posting(session, original_no, *, ledger_no, operated_at):
    preview = ledger_no is None
    lines = session.scalars(select(OperationLedgerLine).where(
        OperationLedgerLine.ledger_no == original_no,
    ).order_by(OperationLedgerLine.line_no)).all()
    if not lines:
        return
    deliveries = {line.order_item_id: line.delivered_quantity_delta for line in lines if line.order_item_id is not None}
    reverse_deliveries(session, deliveries, preview=preview)
    physical, reserved = defaultdict(int), defaultdict(int)
    release = {}
    for line in lines:
        if line.quantity_delta:
            physical[balance_reference(line)] -= line.quantity_delta
        if line.reservation_id is not None:
            reserved[balance_reference(line)] -= line.reserved_quantity_delta
            release[line.reservation_id] = -line.reserved_quantity_delta

    if not preview:
        materials = tuple(MaterialLine(ref, delta) for ref, delta in physical.items() if delta)
        locked = lock_posting_balances(session, materials, physical.keys() | reserved.keys())

    source_deltas = _restore_sources(session, lines)
    reservations = _read_reservations(session, release, preview=True)
    source_reserved = defaultdict(int)
    for key, row in reservations.items():
        source_reserved[row.source_ledger_line_id] += release[key]
    credits = {line.id for line in lines if line.quantity_delta > 0}
    _validate_sources(session, source_deltas, source_reserved, credits, preview=preview)
    if preview:
        return

    reservations = _read_reservations(session, release, preview=False)
    session.add_all([_inverse_line(line, ledger_no) for line in lines])
    session.flush()
    for key, row in reservations.items():
        row.released_at = None if release[key] > 0 else operated_at
    session.flush()
    # Reopen original source identities so older documents can be processed again.
    changes = {key: (source_deltas.get(key, 0), source_reserved.get(key, 0))
               for key in source_deltas.keys() | source_reserved.keys()}
    update_quantities(session, StockSourceBalance, "source_ledger_line_id", changes,
                      quantity_field="remaining_quantity", reserved_field="reserved_quantity")
    apply_balance_updates(session, locked, physical, reserved)
