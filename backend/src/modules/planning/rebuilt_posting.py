"""The sole writer of planning's stock and source quantity projections."""

from dataclasses import dataclass

from domain.material_posting import (
    SourceQuantity,
    SourceRef,
    simulate_posting,
    validate_batch,
)

from modules.customer_orders.rebuilt_order_api import post_locked_deliveries
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_consumption import (
    discover_posting_sources,
    lock_posting_sources,
    write_source_projections,
)
from modules.planning.rebuilt_stock import (
    apply_balance_updates,
    balance_reference,
    lock_posting_balances,
)
from modules.planning.rebuilt_stock_keys import position_values


@dataclass(frozen=True, slots=True)
class PostedBatch:
    material_line_ids: tuple[int, ...]


@dataclass(slots=True)
class PreparedBatch:
    session: object
    transaction: object
    batch: object
    locked: object
    source_rows: dict


def prepare_batch(session, batch, *, record_kind, record_no):
    validate_batch(batch)
    session.flush()
    discovery = discover_posting_sources(session, batch)
    locked = lock_posting_balances(session, batch.materials, discovery.positions.values())
    source_rows = lock_posting_sources(session, discovery)
    return PreparedBatch(session, session.get_transaction(), batch, locked, source_rows)


def post_batch(session, batch, *, ledger_no, operated_at, record_kind, record_no, delivery_locks=None, prepared=None):
    """Caller has protected L1-L4 and declared every source, target and source share."""
    validate_batch(batch)
    if prepared is None:
        prepared = prepare_batch(session, batch, record_kind=record_kind, record_no=record_no)
    if (prepared.session is not session or prepared.transaction is not session.get_transaction()
            or batch != prepared.batch):
        raise DomainError("posting_prepared_changed", "准备后不能改变本次记账内容")
    session.flush()
    locked, source_rows = prepared.locked, prepared.source_rows
    sources = {SourceRef(ledger_line_id=key): SourceQuantity(
        balance_reference(row), row.remaining_quantity,
    ) for key, row in source_rows.items()}
    projection = simulate_posting(
        batch, locked.references,
        {ref: row.quantity for ref, row in locked.rows.items()},
        sources,
    )
    lines = [OperationLedgerLine(
        receipt_item_id=line.receipt_item_id, receipt_lost_quantity=line.receipt_lost_quantity,
        ledger_no=ledger_no, line_no=number, quantity_delta=line.quantity_delta,
        **position_values(locked.references[line.balance]),
    ) for number, line in enumerate(batch.materials, 1)]
    session.add_all(lines)
    session.flush()
    write_source_projections(
        session, batch.materials, locked.references, lines,
        projection.source_physical, projection.edges,
    )
    apply_balance_updates(session, locked, projection.physical)
    if batch.deliveries:
        post_locked_deliveries(session, dict(batch.deliveries), delivery_locks)
        session.add_all([OperationLedgerLine(
            ledger_no=ledger_no, line_no=len(lines) + number,
            order_item_id=item_id, delivered_quantity_delta=quantity,
        ) for number, (item_id, quantity) in enumerate(batch.deliveries, 1)])
    session.flush()
    return PostedBatch(tuple(row.id for row in lines))
