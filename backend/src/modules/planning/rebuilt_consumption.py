"""Lock live source projections and retain explicit source-to-debit-to-output edges."""

from dataclasses import dataclass

from domain.material_posting import SourceRef
from sqlalchemy import or_, select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import (
    StockReservation,
    StockSourceBalance,
)
from modules.planning.persistence_rebuilt_ledger import (
    MaterialStockConsumption,
    OperationLedger,
    OperationLedgerLine,
)
from modules.planning.rebuilt_quantity_sql import update_quantities
from modules.planning.rebuilt_stock import balance_reference
from modules.planning.rebuilt_stock_keys import position_values


@dataclass(slots=True)
class SourceDiscovery:
    source_ids: set
    positions: dict
    releases: dict


@dataclass(frozen=True, slots=True)
class SourceAvailability:
    source_ledger_line_id: int
    balance: object
    remaining_quantity: int
    reserved_quantity: int

    @property
    def available_quantity(self):
        return self.remaining_quantity - self.reserved_quantity


def read_source_availability(session, balances, *, after_id=0, limit=100):
    """Bounded live projection page for explicit selection; ordering is not an allocation policy."""
    if type(limit) is not int or not 1 <= limit <= 500 or type(after_id) is not int or after_id < 0:
        raise DomainError("stock_source_page_invalid", "来源分页范围无效")
    balances = tuple(balances)
    predicates = []
    for kind in ("operation", "warehouse", "transit"):
        ids = {ref.id for ref in balances if ref.location_type == kind}
        if ids:
            predicates.append(getattr(StockSourceBalance, f"stock_in_{kind}_id").in_(ids))
    if not predicates:
        return ()
    rows = session.scalars(select(StockSourceBalance).where(
        or_(*predicates), StockSourceBalance.remaining_quantity > 0,
        StockSourceBalance.source_ledger_line_id > after_id,
    ).order_by(StockSourceBalance.source_ledger_line_id).limit(limit).execution_options(populate_existing=True))
    return tuple(SourceAvailability(row.source_ledger_line_id, balance_reference(row),
                                    row.remaining_quantity, row.reserved_quantity) for row in rows)


def discover_posting_sources(session, batch):
    release_ids = set(batch.release_reservation_ids)
    releases = {row.id: row for row in session.scalars(select(StockReservation).where(
        StockReservation.id.in_(release_ids),
    ))}
    if releases.keys() != release_ids:
        raise DomainError("stock_reservation_missing", "预占记录不存在", status_code=409)
    sources = [take.source for line in batch.materials for take in line.sources]
    sources += [reservation.source for reservation in batch.reservations]
    ids = {source.ledger_line_id for source in sources if source.ledger_line_id is not None}
    ids.update(row.source_ledger_line_id for row in releases.values())
    positions = {row.source_ledger_line_id: balance_reference(row)
                 for row in session.scalars(select(StockSourceBalance).where(
                     StockSourceBalance.source_ledger_line_id.in_(ids),
                 ))}
    if positions.keys() != ids:
        raise DomainError("stock_source_missing", "选定来源不存在，请明确有效来源份额", status_code=409)
    return SourceDiscovery(ids, positions, releases)


def lock_posting_sources(session, discovery):
    rows = {row.source_ledger_line_id: row for row in session.scalars(select(StockSourceBalance).where(
        StockSourceBalance.source_ledger_line_id.in_(discovery.source_ids),
    ).order_by(StockSourceBalance.source_ledger_line_id).with_for_update(
        key_share=True,
    ).execution_options(populate_existing=True))}
    sealed = set(session.scalars(select(OperationLedgerLine.id).join(
        OperationLedger, OperationLedger.no == OperationLedgerLine.ledger_no,
    ).where(OperationLedgerLine.id.in_(discovery.source_ids), OperationLedgerLine.quantity_delta > 0)))
    if rows.keys() != discovery.source_ids or sealed != discovery.source_ids:
        raise DomainError("stock_source_unsealed", "来源操作尚未有效入账", status_code=409)
    if any(balance_reference(row) != discovery.positions[key] for key, row in rows.items()):
        raise DomainError("stock_source_changed", "来源位置发生变化，请重试整个操作", status_code=409)
    return rows


def write_source_projections(session, material_lines, resolved, physical_lines, source_deltas, reserved_deltas, edges):
    for number, (line, physical_line) in enumerate(zip(material_lines, physical_lines, strict=True), 1):
        if line.quantity_delta > 0:
            session.add(StockSourceBalance(
                source_ledger_line_id=physical_line.id, **position_values(resolved[line.balance]),
                remaining_quantity=line.quantity_delta, reserved_quantity=0,
            ))
    session.flush()
    ids = {
        SourceRef(local_line_no=number): row.id for number, row in enumerate(physical_lines, 1)
        if row.quantity_delta > 0
    }

    def actual_id(source):
        return source.ledger_line_id if source.ledger_line_id is not None else ids[source]

    changes = {}
    for source in source_deltas.keys() | reserved_deltas.keys():
        delta, reserved = source_deltas.get(source, 0), reserved_deltas.get(source, 0)
        if delta or reserved:
            changes[actual_id(source)] = (delta, reserved)
    update_quantities(session, StockSourceBalance, "source_ledger_line_id", changes,
                      quantity_field="remaining_quantity", reserved_field="reserved_quantity")
    session.add_all([MaterialStockConsumption(
        source_ledger_line_id=actual_id(source), consumer_ledger_line_id=physical_lines[consumer - 1].id,
        output_ledger_line_id=physical_lines[output - 1].id if output is not None else None, quantity=quantity,
    ) for source, consumer, output, quantity in edges])
    session.flush()
    return actual_id
