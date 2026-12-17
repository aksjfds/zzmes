"""The sole writer of planning's stock, source and reservation quantity projections."""

from collections import defaultdict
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
from modules.planning.rebuilt_reservations import (
    lock_posting_reservations,
    reservation_creation_positions,
    write_reservations,
)
from modules.planning.rebuilt_stock import (
    apply_balance_updates,
    balance_reference,
    lock_posting_balances,
)
from modules.planning.rebuilt_stock_keys import BalanceRef, position_values


@dataclass(frozen=True, slots=True)
class PostedBatch:
    material_line_ids: tuple[int, ...]
    reservation_ids: tuple[int, ...]


@dataclass(slots=True)
class PreparedBatch:
    session: object
    transaction: object
    batch: object
    locked: object
    source_rows: dict
    releases: dict


def prepare_batch(session, batch, *, record_kind, record_no):
    validate_batch(batch)
    session.flush()
    discovery = discover_posting_sources(session, batch)
    locked = lock_posting_balances(session, batch.materials, discovery.positions.values())
    source_rows = lock_posting_sources(session, discovery)
    releases = lock_posting_reservations(session, discovery, record_kind=record_kind, record_no=record_no)
    return PreparedBatch(session, session.get_transaction(), batch, locked, source_rows, releases)


def post_batch(session, batch, *, ledger_no, operated_at, record_kind, record_no, delivery_locks=None, prepared=None):
    """Caller has protected L1-L4 and declared every source, target and source share."""
    validate_batch(batch)
    if prepared is None:
        prepared = prepare_batch(session, batch, record_kind=record_kind, record_no=record_no)
    original = prepared.batch
    if (prepared.session is not session or prepared.transaction is not session.get_transaction()
            or batch.materials != original.materials or batch.deliveries != original.deliveries
            or batch.release_reservation_ids != original.release_reservation_ids
            or not set(original.reservations) <= set(batch.reservations)):
        raise DomainError("posting_prepared_changed", "准备后不能改变本批实物、订单或释放范围")
    if any(item.source.ledger_line_id is not None and item.source.ledger_line_id not in prepared.source_rows
           for item in batch.reservations):
        raise DomainError("posting_prepared_source_changed", "准备后不能增加外部来源锁")
    session.flush()
    locked, source_rows, releases = prepared.locked, prepared.source_rows, prepared.releases
    owners = reservation_creation_positions(session, batch.reservations, ledger_no)
    reserved_by_move_line = defaultdict(int)
    for item in batch.reservations:
        if item.inspection_no is not None:
            if record_kind != "inspection" or item.inspection_no != record_no or item.source.local_line_no is None:
                raise DomainError("inspection_reservation_invalid", "送检预占必须来自本次送检")
        else:
            reserved_by_move_line[item.move_line_id] += item.quantity
    if any(reserved_by_move_line[key] != owner.quantity for key, owner in owners.items()):
        raise DomainError("posting_reservation_quantity_invalid", "来源预占合计必须等于对应交接行数量")
    sources = {SourceRef(ledger_line_id=key): SourceQuantity(
        balance_reference(row), row.remaining_quantity, row.reserved_quantity,
    ) for key, row in source_rows.items()}
    projection = simulate_posting(
        batch, locked.references,
        {ref: (row.quantity, getattr(row, "reserved_quantity", 0)) for ref, row in locked.rows.items()},
        sources, [(row.source_ledger_line_id, row.quantity) for row in releases.values()],
    )
    for item in batch.reservations:
        if item.inspection_no is not None:
            continue
        ref = projection.sources[item.source].balance
        owner = owners[item.move_line_id]
        owner_ref = (BalanceRef("operation", owner.source_stock_in_operation_id)
                     if owner.source_stock_in_operation_id is not None
                     else BalanceRef("warehouse", owner.source_stock_in_warehouse_id))
        if ref.location_type == "transit" or owner_ref != ref:
            raise DomainError("posting_reservation_position_invalid", "预占必须保护该交接的真实来源位置")
    lines = [OperationLedgerLine(
        ledger_no=ledger_no, line_no=number, quantity_delta=line.quantity_delta,
        **position_values(locked.references[line.balance]),
    ) for number, line in enumerate(batch.materials, 1)]
    session.add_all(lines)
    session.flush()
    actual_source_id = write_source_projections(
        session, batch.materials, locked.references, lines,
        projection.source_physical, projection.source_reserved, projection.edges,
    )
    source_positions = {actual_source_id(source): state.balance for source, state in projection.sources.items()}
    reservation_ids, reservation_line_count = write_reservations(
        session, batch, releases, source_positions, actual_source_id,
        ledger_no=ledger_no, operated_at=operated_at, first_line_no=len(lines) + 1,
    )
    apply_balance_updates(session, locked, projection.physical, projection.reserved)
    if batch.deliveries:
        post_locked_deliveries(session, dict(batch.deliveries), delivery_locks)
        session.add_all([OperationLedgerLine(
            ledger_no=ledger_no, line_no=len(lines) + reservation_line_count + number,
            order_item_id=item_id, delivered_quantity_delta=quantity,
        ) for number, (item_id, quantity) in enumerate(batch.deliveries, 1)])
    session.flush()
    return PostedBatch(tuple(row.id for row in lines), reservation_ids)
