"""Move physical stock at creation; dispatch only records who sent the document."""

from collections import Counter
from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import select

from domain.operation_actor import OperationActor
from domain.material_moves import require_totals
from domain.material_posting import MaterialLine, PostingBatch, SourceRef, SourceTake
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import Inspection
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMoveLine, StockInDocument, StockInDocumentItem, StockInOperation, StockInWarehouse,
    StockSourceBalance,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedger, OperationLedgerLine
from modules.planning.rebuilt_material_facts import move_lines
from modules.planning.rebuilt_operations import OperationRequest, run_operation
from modules.planning.rebuilt_stock import balance_reference
from modules.planning.rebuilt_stock_keys import BalanceRef, BalanceTarget, DocumentStockKey


@dataclass(frozen=True, slots=True)
class DocumentShare:
    line: MaterialMoveLine | Inspection
    item_id: int
    balance: StockInOperation | StockInWarehouse
    quantity: int
    ref: BalanceRef
    source: SourceRef


@dataclass(frozen=True, slots=True)
class Transfer:
    balance: BalanceTarget
    stock_id: int
    source: SourceRef
    item: StockInDocumentItem


def post_document(session, journal, transfers, *, materials=(), create_lines=None, original_no=None):
    """One debit/credit pair per immutable source, including same-journal production outputs."""
    movements = list(materials)
    if not transfers:
        raise DomainError("document_empty", "单据没有可转入的物料", status_code=409)
    for transfer in transfers:
        quantity = transfer.item.quantity
        take = SourceTake(transfer.source, quantity, len(movements) + 2)
        movements.append(MaterialLine(transfer.balance, -quantity, (take,)))
        movements.append(MaterialLine(DocumentStockKey(original_no or journal.no, transfer.stock_id), quantity))
    batch = PostingBatch(materials=tuple(movements))
    if create_lines:
        lines = create_lines(journal.prepare(batch))
        for line, transfer in zip(lines, transfers, strict=True):
            transfer.item.move_line_id = line.id
    posted = journal.post(batch)
    credits = posted.material_line_ids[len(materials) + 1::2]
    positions = dict(session.execute(select(
        OperationLedgerLine.id, OperationLedgerLine.stock_in_document_id,
    ).where(OperationLedgerLine.id.in_(credits))).all())
    for transfer, credit in zip(transfers, credits, strict=True):
        item, source = transfer.item, transfer.source
        item.source_ledger_line_id = source.ledger_line_id or posted.material_line_ids[source.local_line_no - 1]
        item.stock_in_document_id = positions[credit]
        item.credit_line_id = credit
        session.add(item)
    session.flush()
    return posted


def move_to_document(session, journal, groups):
    transfers = [
        Transfer(share.ref, line.stock_id, share.source,
                 StockInDocumentItem(move_line_id=line.id, quantity=share.quantity))
        for line, shares in groups for share in shares
    ]
    return post_document(session, journal, transfers)


def output_to_document(session, journal, materials, outputs, *, inspection_no=None, create_lines=None):
    transfers = [
        Transfer(key, key.stock_id, SourceRef(local_line_no=credit_no),
                 StockInDocumentItem(inspection_no=inspection_no, quantity=quantity))
        for credit_no, key, quantity in outputs
    ]
    return post_document(session, journal, transfers, materials=materials, create_lines=create_lines)


def _items(document, lines):
    item = StockInDocumentItem
    return (item.inspection_no == document.no if isinstance(document, Inspection)
            else item.move_line_id.in_(list(lines)))


def document_shares(session, document, *, lines=None):
    if isinstance(document, Inspection):
        lines = {None: document}
    else:
        rows = move_lines(session, document.no) if lines is None else lines
        lines = {line.id: line for line in rows}
    item = StockInDocumentItem
    query = select(item, StockInOperation, StockInWarehouse).select_from(item).join(
        OperationLedgerLine, OperationLedgerLine.id == item.source_ledger_line_id,
    ).outerjoin(StockInOperation, StockInOperation.id == OperationLedgerLine.stock_in_operation_id).outerjoin(
        StockInWarehouse, StockInWarehouse.id == OperationLedgerLine.stock_in_warehouse_id,
    ).join(StockInDocument, StockInDocument.id == item.stock_in_document_id).join(
        StockSourceBalance, StockSourceBalance.source_ledger_line_id == item.credit_line_id,
    ).where(
        _items(document, lines), StockInDocument.created_ledger_no == document.created_ledger_no,
        StockSourceBalance.stock_in_document_id == item.stock_in_document_id,
        StockSourceBalance.remaining_quantity == item.quantity,
    )
    shares, totals = [], Counter()
    for detail, operation, warehouse in session.execute(query.order_by(item.id)):
        line, balance = lines[detail.move_line_id], operation or warehouse
        if not balance or balance.stock_id != line.stock_id:
            raise DomainError("document_source_changed", "单据来源物料不一致", status_code=409)
        shares.append(DocumentShare(line, detail.id, balance, detail.quantity,
                                    BalanceRef("document", detail.stock_in_document_id),
                                    SourceRef(ledger_line_id=detail.credit_line_id)))
        totals[detail.move_line_id] += detail.quantity
    require_totals({key: line.quantity for key, line in lines.items()}, totals)
    return shares


def restore_legacy_document(session, document):
    """Older receipts predate document balances. Backfill only once, when reopened."""
    if session.scalar(select(StockInDocument.id).where(
        StockInDocument.created_ledger_no == document.created_ledger_no,
    ).limit(1)) is not None:
        return
    created = session.get(OperationLedger, document.created_ledger_no)
    actor = OperationActor(created.actor_id, "production", created.department_code, frozenset())
    request = OperationRequest(uuid4(), "document_stock_opening", actor, {"created_ledger_no": created.no})
    lines = ({None: document} if isinstance(document, Inspection)
             else {line.id: line for line in move_lines(session, document.no)})
    item = StockInDocumentItem
    rows = session.execute(select(item, OperationLedgerLine).join(
        OperationLedgerLine, OperationLedgerLine.id == item.source_ledger_line_id,
    ).where(_items(document, lines), item.credit_line_id.is_(None)).order_by(item.id))
    transfers, totals = [], Counter()
    for detail, origin in rows:
        totals[detail.move_line_id] += detail.quantity
        transfers.append(Transfer(balance_reference(origin), lines[detail.move_line_id].stock_id,
                                  SourceRef(ledger_line_id=origin.id), detail))
    require_totals({key: line.quantity for key, line in lines.items()}, totals)

    def post(journal):
        journal.record(created.record_kind, created.record_no)
        post_document(session, journal, transfers, original_no=created.no)
        return {"created_ledger_no": created.no}

    run_operation(session, request, post)
