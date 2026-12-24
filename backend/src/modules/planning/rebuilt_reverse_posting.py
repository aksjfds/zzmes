"""Invert one sealed batch against its actual sources, never against fungible balance totals."""

from collections import defaultdict

from domain.material_posting import MaterialLine
from sqlalchemy import or_, select

from modules.customer_orders.rebuilt_order_api import reverse_deliveries
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import StockInDocument, StockInDocumentItem, StockSourceBalance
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


def _restore_sources(session, lines, edges=None):
    # Internal credits consumed within the same operation cancel out here.
    physical = {line.id: -line.quantity_delta for line in lines if line.quantity_delta > 0}
    debits = {line.id: -line.quantity_delta for line in lines if line.quantity_delta < 0}
    if debits:
        if edges is None:
            edges = session.scalars(select(MaterialStockConsumption).where(
                MaterialStockConsumption.consumer_ledger_line_id.in_(debits),
            ))
        for edge in edges:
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
    _conflict("该笔物料已被使用，请先撤回后续操作")


def _source_rows(session, ids, *, preview):
    if not ids:
        return []
    query = select(StockSourceBalance, OperationLedgerLine.quantity_delta).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).where(StockSourceBalance.source_ledger_line_id.in_(ids)).order_by(StockSourceBalance.source_ledger_line_id)
    if not preview:
        query = query.with_for_update(of=StockSourceBalance, key_share=True)
    return session.execute(query.execution_options(populate_existing=True)).all()


def _validate_sources(session, physical, credits, *, preview, balances=None):
    if balances is None or not preview:
        rows = _source_rows(session, physical.keys(), preview=preview)
    else:
        rows = [balances[key] for key in physical if key in balances]
    if len(rows) != len(physical):
        _conflict("原流水来源记录不完整")
    for source, capacity in rows:
        key = source.source_ledger_line_id
        remaining = source.remaining_quantity + physical.get(key, 0)
        if key in credits and remaining:
            if balances is not None and preview:
                _conflict("物料已被使用")
            _source_blocker(session, key)
        if not 0 <= remaining <= capacity:
            _conflict("来源数量与原流水不符，不能撤回")


def _related_ledgers(numbers):
    # Older documents transferred their stock on dispatch or migration. Cancel those
    # movements together with the creation, even if the creation itself had no lines.
    line = OperationLedgerLine
    return select(StockInDocument.created_ledger_no.label("original"), line.ledger_no).select_from(StockInDocument).join(
        StockInDocumentItem, StockInDocumentItem.stock_in_document_id == StockInDocument.id,
    ).join(line, line.id == StockInDocumentItem.credit_line_id).where(
        StockInDocument.created_ledger_no.in_(numbers), line.ledger_no != StockInDocument.created_ledger_no,
    ).correlate(None)


def _original_lines(session, original_no):
    line = OperationLedgerLine
    related = _related_ledgers([original_no]).with_only_columns(line.ledger_no)
    return session.scalars(select(line).where(
        or_(line.ledger_no == original_no, line.ledger_no.in_(related)),
    ).order_by(line.ledger_no, line.line_no)).all()


def _inverse_line(line, ledger_no, number):
    return OperationLedgerLine(
        ledger_no=ledger_no, line_no=number,
        stock_in_document_id=line.stock_in_document_id,
        stock_in_operation_id=line.stock_in_operation_id,
        stock_in_warehouse_id=line.stock_in_warehouse_id,
        order_item_id=line.order_item_id,
        quantity_delta=-line.quantity_delta,
        delivered_quantity_delta=-line.delivered_quantity_delta,
    )


def reversible_postings(session, numbers):
    """Batch read the page, but test each original against the unmodified source balances."""
    if not numbers:
        return set()
    groups = defaultdict(list)
    line = OperationLedgerLine
    related = _related_ledgers(numbers).distinct().subquery()
    direct = select(line.ledger_no.label("original"), line.id).where(line.ledger_no.in_(numbers))
    legacy = select(related.c.original, line.id).join_from(related, line, line.ledger_no == related.c.ledger_no)
    keys = direct.union_all(legacy).subquery()
    query = select(keys.c.original, line).join_from(keys, line, line.id == keys.c.id).order_by(line.ledger_no, line.line_no)
    debits, sources = set(), set()
    for number, row in session.execute(query):
        groups[number].append(row)
        if row.quantity_delta < 0:
            debits.add(row.id)
        elif row.quantity_delta > 0:
            sources.add(row.id)
    edges = defaultdict(list)
    if debits:
        for edge in session.scalars(select(MaterialStockConsumption).where(
            MaterialStockConsumption.consumer_ledger_line_id.in_(debits),
        )):
            edges[edge.consumer_ledger_line_id].append(edge)
            sources.add(edge.source_ledger_line_id)
    balances = {row[0].source_ledger_line_id: row for row in _source_rows(session, sources, preview=True)}
    allowed = set()
    for number in numbers:
        lines = groups[number]
        try:
            deliveries = {row.order_item_id: row.delivered_quantity_delta for row in lines if row.order_item_id is not None}
            reverse_deliveries(session, deliveries, preview=True)
            for row in lines:
                if row.quantity_delta:
                    balance_reference(row)
            consumed = (edge for row in lines for edge in edges[row.id])
            physical = _restore_sources(session, lines, consumed)
            credits = {row.id for row in lines if row.quantity_delta > 0}
            _validate_sources(session, physical, credits, preview=True, balances=balances)
        except DomainError:
            continue
        allowed.add(number)
    return allowed


def validate_reverse_posting(session, original_no):
    reverse_posting(session, original_no, ledger_no=None, operated_at=None)


def reverse_posting(session, original_no, *, ledger_no, operated_at):
    preview = ledger_no is None
    lines = _original_lines(session, original_no)
    if not lines:
        return
    deliveries = {line.order_item_id: line.delivered_quantity_delta for line in lines if line.order_item_id is not None}
    reverse_deliveries(session, deliveries, preview=preview)
    physical = defaultdict(int)
    for line in lines:
        if line.quantity_delta:
            physical[balance_reference(line)] -= line.quantity_delta

    if not preview:
        materials = tuple(MaterialLine(ref, delta) for ref, delta in physical.items() if delta)
        locked = lock_posting_balances(session, materials, physical.keys())

    source_deltas = _restore_sources(session, lines)
    credits = {line.id for line in lines if line.quantity_delta > 0}
    _validate_sources(session, source_deltas, credits, preview=preview)
    if preview:
        return

    session.add_all([_inverse_line(line, ledger_no, i) for i, line in enumerate(lines, 1)])
    session.flush()
    # Reopen original source identities, including a document's own credits on receipt reversal.
    changes = {key: delta for key, delta in source_deltas.items() if delta}
    update_quantities(session, StockSourceBalance, "source_ledger_line_id", changes,
                      quantity_field="remaining_quantity")
    apply_balance_updates(session, locked, physical)
