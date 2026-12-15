"""Current balances and immutable document bindings for material movements."""

from dataclasses import dataclass

from domain.material_handoffs import require_totals
from domain.material_posting import SourceRef
from sqlalchemy import select, true, union_all
from sqlalchemy.orm import aliased

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import (
    MaterialHandoff,
    MaterialHandoffLine,
    MaterialRequest,
    MaterialRequestItem,
    Stock,
    StockInOperation,
    StockInTransit,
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

BALANCE_MODELS = {"operation": StockInOperation, "warehouse": StockInWarehouse, "transit": StockInTransit}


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
    handoff_type: str | None = None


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


def handoff_lines(session, number):
    return tuple(session.scalars(select(MaterialHandoffLine).where(
        MaterialHandoffLine.handoff_no == number,
    ).order_by(MaterialHandoffLine.line_no)))


def handoff_source_results():
    """A later NC→CNC movement follows the prior whole QC return's actual result."""
    current = MaterialHandoffLine
    previous = aliased(MaterialHandoffLine)
    receipt = aliased(MaterialHandoff)
    previous_results = select(previous.inspection_result_no.label("result_no")).where(
        previous.handoff_no == receipt.no, previous.inspection_result_no.is_not(None),
    ).distinct().correlate(receipt).lateral()
    direct = select(current.id.label("handoff_line_id"), current.inspection_result_no.label("result_no")).where(
        current.inspection_result_no.is_not(None),
    )
    returned = select(current.id.label("handoff_line_id"), previous_results.c.result_no).select_from(
        current,
    ).join(StockReservation, StockReservation.handoff_line_id == current.id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockReservation.source_ledger_line_id,
    ).join(receipt, receipt.received_ledger_no == OperationLedgerLine.ledger_no).join(previous_results, true()).where(
        current.inspection_result_no.is_(None), current.source_stock_in_operation_id.is_not(None),
        receipt.handoff_type == "passed_transfer",
    )
    return union_all(direct, returned).subquery()


def discover_material(session, *, request_no=None, handoff_no=None):
    if (request_no is None) == (handoff_no is None):
        raise ValueError("Discover one material document")
    if request_no is not None:
        row = found(session, MaterialRequest, request_no)
        return MaterialBinding((row.target_task_id,), (DocumentKey("material_request", row.no),))
    head = found(session, MaterialHandoff, handoff_no)
    rows = handoff_lines(session, head.no)
    task_ids = {row.target_task_id for row in rows if row.target_task_id is not None}
    task_ids.update(session.scalars(select(StockInOperation.task_id).where(
        StockInOperation.id.in_([row.source_stock_in_operation_id for row in rows]),
    )))
    docs = [DocumentKey("material_handoff", head.no)]
    if head.request_no:
        docs.append(DocumentKey("material_request", head.request_no))
    return MaterialBinding(tuple(sorted(task_ids)), tuple(docs), head.handoff_type)


def stock_edition_keys(session, ids):
    return frozenset((stock.product_code, stock.version, stock.edition)
                     for _, stock in warehouse_stocks(session, ids).values())


def warehouse_source_groups(session, groups):
    """Read all explicit shares once; groups may consume different parts of one credit."""
    ids = {item.source_ledger_line_id for _, selections in groups.values() for item in selections}
    rows = {source.source_ledger_line_id: (source, balance) for source, balance in session.execute(
        select(StockSourceBalance, StockInWarehouse).join(
            StockInWarehouse, StockInWarehouse.id == StockSourceBalance.stock_in_warehouse_id,
        ).where(StockSourceBalance.source_ledger_line_id.in_(ids))
    )}
    if rows.keys() != ids:
        raise DomainError("warehouse_source_missing", "选定来源不是有效在仓来源")
    result = {}
    for key, (balance_id, selections) in groups.items():
        selected_ids = [item.source_ledger_line_id for item in selections]
        if not selected_ids or len(set(selected_ids)) != len(selected_ids):
            raise DomainError("warehouse_source_duplicate", "请选择不重复的实际来源份额")
        selected = []
        for item in selections:
            source, balance = rows[item.source_ledger_line_id]
            if balance.id != balance_id or item.quantity > source.remaining_quantity - source.reserved_quantity:
                raise DomainError("warehouse_source_unavailable", "来源不属于选定仓料或可用数量不足", status_code=409)
            selected.append(MaterialSource(item.source_ledger_line_id, item.quantity, "warehouse", balance))
        result[key] = tuple(selected)
    return result


def reserved_handoff_sources(session, lines):
    by_id = {line.id: line for line in lines}
    reservations = tuple(session.scalars(select(StockReservation).where(
        StockReservation.handoff_line_id.in_(by_id), StockReservation.released_at.is_(None),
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
        line = by_id[reservation.handoff_line_id]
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


def transit_handoff_sources(session, head, lines):
    by_id = {line.id: line for line in lines}
    rows = session.execute(select(StockSourceBalance, StockInTransit).join(
        StockInTransit, StockInTransit.id == StockSourceBalance.stock_in_transit_id,
    ).join(OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id).where(
        StockInTransit.handoff_line_id.in_(by_id), StockSourceBalance.remaining_quantity > 0,
        OperationLedgerLine.ledger_no == head.confirmed_ledger_no,
    ).order_by(StockSourceBalance.source_ledger_line_id))
    totals, result = dict.fromkeys(by_id, 0), []
    for source, balance in rows:
        result.append((by_id[balance.handoff_line_id], MaterialSource(
            source.source_ledger_line_id, source.remaining_quantity, "transit", balance,
        )))
        totals[balance.handoff_line_id] += source.remaining_quantity
    require_totals({line.id: line.quantity for line in lines}, totals)
    return tuple(result)


def material_outcome(kind, number, quantity, state):
    return {"data": {"record_kind": kind, "record_no": number, "quantity": quantity, "state": state}}
