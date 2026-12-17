"""Post real handoff reservations, never derive them from unrelated pending documents."""

from sqlalchemy import select, update

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    StockReservation,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_stock_keys import position_values


def lock_posting_reservations(session, discovery, *, record_kind, record_no):
    ids = set(discovery.releases)
    rows = {row.id: row for row in session.scalars(select(StockReservation).where(
        StockReservation.id.in_(ids),
    ).order_by(StockReservation.id).with_for_update(
        key_share=True,
    ).execution_options(populate_existing=True))}
    owners = dict(session.execute(select(StockReservation.id, MaterialMoveLine.move_no).join(
        MaterialMoveLine, MaterialMoveLine.id == StockReservation.move_line_id,
    ).where(StockReservation.id.in_(ids))).all())
    if rows.keys() != ids or any(
        row.released_at is not None or row.source_ledger_line_id != discovery.releases[key].source_ledger_line_id
        or record_kind not in {"material_move", "inspection"}
        or (row.inspection_no if record_kind == "inspection" else owners.get(key)) != record_no
        for key, row in rows.items()
    ):
        raise DomainError("stock_reservation_conflict", "只能完整释放本单据尚未释放的预占", status_code=409)
    return rows


def reservation_creation_positions(session, reservations, operation_no):
    ids = {item.move_line_id for item in reservations if item.move_line_id is not None}
    rows = {row.id: row for row in session.scalars(select(MaterialMoveLine).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).where(MaterialMoveLine.id.in_(ids), MaterialMove.created_ledger_no == operation_no))}
    if rows.keys() != ids:
        raise DomainError("stock_reservation_owner_invalid", "只能在创建交接的操作内建立预占", status_code=409)
    return rows


def write_reservations(session, batch, releases, states, actual_source_id, *, ledger_no, operated_at, first_line_no):
    lines, created_ids = [], []
    if any(operated_at < row.reserved_at for row in releases.values()):
        raise DomainError("stock_reservation_time_invalid", "操作时间早于预占，请重新办理整笔操作", status_code=409)
    if releases:
        changed = set(session.scalars(update(StockReservation).where(
            StockReservation.id.in_(releases), StockReservation.released_at.is_(None),
        ).values(released_at=operated_at).returning(StockReservation.id).execution_options(synchronize_session=False)))
        if changed != releases.keys():
            raise DomainError("stock_reservation_released", "预占已经释放", status_code=409)
    losses = dict(batch.receipt_losses)
    if len(losses) != len(batch.receipt_losses) or not losses.keys() <= releases.keys():
        raise DomainError("receipt_loss_invalid", "遗失数量必须关联本次释放的预占")
    for reservation_id, row in sorted(releases.items()):
        ref = states[row.source_ledger_line_id]
        lines.append(OperationLedgerLine(ledger_no=ledger_no, line_no=first_line_no + len(lines),
                                         reservation_id=row.id, reserved_quantity_delta=-row.quantity,
                                         receipt_lost_quantity=losses.get(row.id, 0),
                                         **position_values(ref)))
    facts = [StockReservation(move_line_id=item.move_line_id, inspection_no=item.inspection_no,
                             source_ledger_line_id=actual_source_id(item.source), quantity=item.quantity,
                             reserved_at=operated_at) for item in batch.reservations]
    session.add_all(facts)
    session.flush()
    for item, fact in zip(batch.reservations, facts, strict=True):
        ref = states[actual_source_id(item.source)]
        created_ids.append(fact.id)
        lines.append(OperationLedgerLine(ledger_no=ledger_no, line_no=first_line_no + len(lines),
                                         reservation_id=fact.id, reserved_quantity_delta=item.quantity,
                                         **position_values(ref)))
    session.add_all(lines)
    session.flush()
    return tuple(created_ids), len(lines)
