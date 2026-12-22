"""Current balances and immutable document bindings for material movements."""

from collections import defaultdict, deque
from dataclasses import dataclass

from domain.material_moves import require_totals
from domain.material_posting import SourceRef, require_quantity
from sqlalchemy import select, true, union_all
from sqlalchemy.orm import aliased

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import InspectionResult
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    MaterialRequest,
    MaterialRequestItem,
    Stock,
    StockInOperation,
    StockInWarehouse,
    StockReservation,
    StockSourceBalance,
    WarehouseBin,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_execution_facts import found
from modules.planning.rebuilt_operation_access import require_department_operation
from modules.planning.rebuilt_operation_locks import DocumentKey
from modules.planning.rebuilt_stock_keys import BalanceRef

BALANCE_MODELS = {"operation": StockInOperation, "warehouse": StockInWarehouse}


@dataclass(frozen=True, slots=True)
class MaterialSource:
    source_ledger_line_id: int
    quantity: int
    location_type: str
    balance: object

    @property
    def ref(self):
        return BalanceRef(self.location_type, self.balance.id)

    @property
    def source(self):
        return SourceRef(ledger_line_id=self.source_ledger_line_id)


@dataclass(frozen=True, slots=True)
class MaterialBinding:
    task_ids: tuple[int, ...]
    documents: tuple[DocumentKey, ...]
    move_type: str | None = None


def warehouse(session, code, *, lock=False):
    row = session.get(WarehouseBin, code, with_for_update={"read": True} if lock else None, populate_existing=True)
    if row is None:
        raise DomainError("warehouse_missing", "仓位不存在", status_code=404)
    return row


def require_warehouse_access(session, actor, code, permission):
    row = warehouse(session, code)
    require_department_operation(actor, row.department_code, permission)
    return row


def warehouse_stocks(session, ids):
    ids = set(ids)
    rows = {balance.id: (balance, stock) for balance, stock in session.execute(
        select(StockInWarehouse, Stock).join(Stock, Stock.id == StockInWarehouse.stock_id).where(
            StockInWarehouse.id.in_(ids),
        )
    )}
    if rows.keys() != ids:
        raise DomainError("warehouse_stock_missing", "所选在仓物料不存在", status_code=404)
    return rows


def request_items(session, number):
    return tuple(session.scalars(select(MaterialRequestItem).where(
        MaterialRequestItem.request_no == number,
    ).order_by(MaterialRequestItem.line_no)))


def move_lines(session, number):
    return tuple(session.scalars(select(MaterialMoveLine).where(
        MaterialMoveLine.move_no == number,
    ).order_by(MaterialMoveLine.line_no)))


def handoff_source_results():
    """A later NC→CNC movement follows the prior whole QC return's actual result."""
    current = MaterialMoveLine
    previous = aliased(MaterialMoveLine)
    receipt = aliased(MaterialMove)
    previous_results = select(previous.inspection_result_no.label("result_no")).where(
        previous.move_no == receipt.no, previous.inspection_result_no.is_not(None),
    ).distinct().correlate(receipt).lateral()
    direct = select(current.id.label("move_line_id"), current.inspection_result_no.label("result_no")).where(
        current.inspection_result_no.is_not(None),
    )
    returned = select(current.id.label("move_line_id"), previous_results.c.result_no).select_from(
        current,
    ).join(StockReservation, StockReservation.move_line_id == current.id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockReservation.source_ledger_line_id,
    ).join(receipt, receipt.received_ledger_no == OperationLedgerLine.ledger_no).join(previous_results, true()).where(
        current.inspection_result_no.is_(None), current.source_stock_in_operation_id.is_not(None),
        receipt.move_type == "passed_transfer",
    )
    processed = select(current.id.label("move_line_id"), InspectionResult.no.label("result_no")).select_from(
        current,
    ).join(StockReservation, StockReservation.move_line_id == current.id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockReservation.source_ledger_line_id,
    ).join(InspectionResult, InspectionResult.created_ledger_no == OperationLedgerLine.ledger_no).where(
        current.inspection_result_no.is_(None), current.source_stock_in_operation_id.is_not(None),
        InspectionResult.inspection_no.is_(None),
    )
    return union_all(direct, returned, processed).subquery()


def discover_material(session, *, request_no=None, move_no=None):
    if (request_no is None) == (move_no is None):
        raise ValueError("Discover one material document")
    if request_no is not None:
        row = found(session, MaterialRequest, request_no)
        return MaterialBinding((row.target_task_id,), (DocumentKey("material_request", row.no),))
    head = found(session, MaterialMove, move_no)
    rows = move_lines(session, head.no)
    task_ids = {row.target_task_id for row in rows if row.target_task_id is not None}
    task_ids.update(session.scalars(select(StockInOperation.task_id).where(
        StockInOperation.id.in_([row.source_stock_in_operation_id for row in rows]),
    )))
    docs = [DocumentKey("material_move", head.no)]
    if head.request_no:
        docs.append(DocumentKey("material_request", head.request_no))
    return MaterialBinding(tuple(sorted(task_ids)), tuple(docs), head.move_type)


def stock_edition_keys(session, ids):
    return frozenset((stock.product_code, stock.version, stock.edition)
                     for _, stock in warehouse_stocks(session, ids).values())


def fifo_groups(session, groups, location="warehouse", *, allowed_ids=None):
    """Allocate (balance id, quantity) requests in document order from shared FIFO queues."""
    model = BALANCE_MODELS[location]
    source = StockSourceBalance
    balance_id = getattr(source, f"stock_in_{location}_id")
    needs = defaultdict(int)
    for identity, quantity in groups.values():
        require_quantity(quantity)
        needs[identity] += quantity
    query = select(source, model).join_from(source, model, model.id == balance_id).where(
        balance_id.in_(tuple(needs)), source.remaining_quantity > source.reserved_quantity,
    ).order_by(source.source_ledger_line_id)
    if allowed_ids is not None:
        query = query.where(source.source_ledger_line_id.in_(allowed_ids))
    queues = defaultdict(deque)
    remaining = {}
    with session.execute(query.execution_options(yield_per=256)) as rows:
        for credit, balance in rows:
            if balance.id not in needs:
                continue
            number = credit.source_ledger_line_id
            queues[balance.id].append((number, balance))
            remaining[number] = credit.remaining_quantity - credit.reserved_quantity
            needs[balance.id] -= remaining[number]
            if needs[balance.id] <= 0:
                del needs[balance.id]
                if not needs:
                    break

    result = {}
    for key, (identity, quantity) in groups.items():
        shares = []
        queue = queues[identity]
        while quantity and queue:
            number, balance = queue[0]
            take = min(quantity, remaining[number])
            shares.append(MaterialSource(number, take, location, balance))
            quantity -= take
            remaining[number] -= take
            if not remaining[number]:
                queue.popleft()
        if quantity:
            raise DomainError("material_quantity_insufficient", "可用数量不足，请刷新后重试", status_code=409)
        result[key] = tuple(shares)
    return result


def reserved_handoff_sources(session, lines):
    by_id = {line.id: line for line in lines}
    reservations = tuple(session.scalars(select(StockReservation).where(
        StockReservation.move_line_id.in_(by_id), StockReservation.released_at.is_(None),
    ).order_by(StockReservation.id)))
    projections = {row.source_ledger_line_id: row for row in session.scalars(select(StockSourceBalance).where(
        StockSourceBalance.source_ledger_line_id.in_([row.source_ledger_line_id for row in reservations]),
    ))}
    balances = {}
    for kind in ("operation", "warehouse"):
        model = BALANCE_MODELS[kind]
        ids = {getattr(line, f"source_stock_in_{kind}_id") for line in lines}
        balances[kind] = {row.id: row for row in session.scalars(select(model).where(model.id.in_(ids)))}
    totals, result = dict.fromkeys(by_id, 0), []
    for reservation in reservations:
        line = by_id[reservation.move_line_id]
        kind = "operation" if line.source_stock_in_operation_id is not None else "warehouse"
        balance_id = getattr(line, f"source_stock_in_{kind}_id")
        source = projections.get(reservation.source_ledger_line_id)
        if (source is None or getattr(source, f"stock_in_{kind}_id") != balance_id
                or source.remaining_quantity < reservation.quantity or source.reserved_quantity < reservation.quantity):
            raise DomainError("handoff_source_changed", "交接预占来源不完整", status_code=409)
        result.append((line, MaterialSource(reservation.source_ledger_line_id, reservation.quantity,
                                             kind, balances[kind][balance_id])))
        totals[line.id] += reservation.quantity
    require_totals({line.id: line.quantity for line in lines}, totals)
    return tuple(result), tuple(row.id for row in reservations)


def material_outcome(kind, number, quantity, state):
    return {"data": {"record_kind": kind, "record_no": number, "quantity": quantity, "state": state}}
