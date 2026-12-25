"""Current balances and immutable document bindings for material movements."""

from collections import defaultdict, deque
from dataclasses import dataclass

from domain.material_posting import SourceRef, require_quantity
from sqlalchemy import func, select, true, union_all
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
    StockInDocumentItem,
    StockProgress,
    StockSourceBalance,
    WarehouseBin,
)
from modules.planning.persistence_rebuilt_ledger import MaterialStockConsumption, OperationLedgerLine
from modules.planning.rebuilt_execution_facts import found
from modules.planning.rebuilt_operation_access import require_department_operation
from modules.planning.rebuilt_operation_locks import DocumentKey
from modules.planning.rebuilt_stock_keys import BalanceRef
from modules.planning.rebuilt_warehouse_scope import require_bins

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
    require_bins(actor, (code,))
    row = warehouse(session, code)
    require_department_operation(actor, row.department_code, permission)
    return row


def require_warehouse_accesses(session, actor, codes, permission):
    codes = set(codes)
    require_bins(actor, codes)
    if codes:
        bins = session.execute(select(WarehouseBin.code, WarehouseBin.department_code).where(
            WarehouseBin.code.in_(codes),
        )).all()
        if len(bins) != len(codes):
            raise DomainError("warehouse_missing", "仓位不存在", status_code=404)
        for _, department in bins:
            require_department_operation(actor, department, permission)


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


def remaining_request_quantities(session, task, policy, *, issued_only=False):
    limits = policy.request_limits(task)
    # 未发申请按申请数占额度，开单后按发料数计算。取消的发料明细不参与。
    line = MaterialMoveLine
    amount = line.quantity if issued_only else func.coalesce(line.quantity, MaterialRequestItem.quantity)
    used = select(Stock.item_code, func.sum(amount)).select_from(MaterialRequest).join(
        MaterialRequestItem, MaterialRequestItem.request_no == MaterialRequest.no,
    ).join(
        line, (line.request_item_id == MaterialRequestItem.id) & line.reversed_by.is_(None), isouter=not issued_only,
    ).join(StockInWarehouse, StockInWarehouse.id == MaterialRequestItem.stock_in_warehouse_id).join(
        Stock, Stock.id == StockInWarehouse.stock_id,
    ).join(StockProgress, StockProgress.id == StockInWarehouse.progress_id).where(
        MaterialRequest.target_task_id == task.id, MaterialRequest.reversed_by.is_(None),
        StockProgress.freeze_task_id.is_(None),
    ).group_by(Stock.item_code)
    for code, quantity in session.execute(used):
        limits[code] = max(0, limits.get(code, 0) - int(quantity))
    return limits


def pending_reclaims(session, balance_ids):
    """An issued request already reduced the warehouse balance. Count only open requests."""
    if not balance_ids:
        return {}
    item = MaterialRequestItem
    issued = select(MaterialMove.no).where(
        MaterialMove.request_no == MaterialRequest.no, MaterialMove.reversed_by.is_(None),
    ).exists()
    query = select(item.stock_in_warehouse_id, func.sum(item.quantity)).join_from(
        item, MaterialRequest, MaterialRequest.no == item.request_no,
    ).where(item.stock_in_warehouse_id.in_(balance_ids), MaterialRequest.reversed_by.is_(None), ~issued)
    return {key: int(count) for key, count in session.execute(query.group_by(item.stock_in_warehouse_id))}


def request_items(session, number):
    return tuple(session.scalars(select(MaterialRequestItem).where(
        MaterialRequestItem.request_no == number,
    ).order_by(MaterialRequestItem.line_no)))


def move_lines(session, number):
    return tuple(session.scalars(select(MaterialMoveLine).where(
        MaterialMoveLine.move_no == number,
    ).order_by(MaterialMoveLine.line_no)))


def reclaim_results():
    """Follow each received pick share back to its own freeze inspection, even on mixed requests."""
    pick, intake = aliased(StockInDocumentItem), aliased(StockInDocumentItem)
    picked, stored = aliased(MaterialStockConsumption), aliased(MaterialStockConsumption)
    line = aliased(MaterialMoveLine)
    return select(
        picked.output_ledger_line_id.label("source_id"), line.inspection_result_no.label("result_no"),
    ).select_from(picked).join(pick, pick.credit_line_id == picked.source_ledger_line_id).join(
        stored, stored.output_ledger_line_id == pick.source_ledger_line_id,
    ).join(intake, intake.credit_line_id == stored.source_ledger_line_id).join(
        line, line.id == intake.move_line_id,
    ).join(StockProgress, StockProgress.id == line.target_progress_id).where(
        picked.output_ledger_line_id.is_not(None), line.result_type == "passed", StockProgress.freeze_task_id.is_not(None),
    ).subquery()


def handoff_source_results():
    """A later NC→CNC movement follows the prior whole QC return's actual result."""
    current = MaterialMoveLine
    previous = aliased(MaterialMoveLine)
    receipt = aliased(MaterialMove)
    previous_results = select(previous.inspection_result_no.label("result_no")).where(
        previous.move_no == receipt.no, previous.result_type == "passed", previous.inspection_result_no.is_not(None),
    ).distinct().correlate(receipt).lateral()
    direct = select(current.id.label("move_line_id"), current.inspection_result_no.label("result_no")).where(
        current.inspection_result_no.is_not(None),
    )
    returned = select(current.id.label("move_line_id"), previous_results.c.result_no).select_from(
        current,
    ).join(StockInDocumentItem, StockInDocumentItem.move_line_id == current.id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockInDocumentItem.source_ledger_line_id,
    ).join(receipt, receipt.received_ledger_no == OperationLedgerLine.ledger_no).join(previous_results, true()).where(
        current.inspection_result_no.is_(None), current.source_stock_in_operation_id.is_not(None),
        receipt.move_type == "return_transfer",
    )
    processed = select(current.id.label("move_line_id"), InspectionResult.no.label("result_no")).select_from(
        current,
    ).join(StockInDocumentItem, StockInDocumentItem.move_line_id == current.id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockInDocumentItem.source_ledger_line_id,
    ).join(InspectionResult, InspectionResult.created_ledger_no == OperationLedgerLine.ledger_no).where(
        current.inspection_result_no.is_(None), current.source_stock_in_operation_id.is_not(None),
        InspectionResult.inspection_no.is_(None),
    )
    reclaimed = reclaim_results()
    restored = select(current.id.label("move_line_id"), reclaimed.c.result_no).join_from(
        current, StockInDocumentItem, StockInDocumentItem.move_line_id == current.id,
    ).join(reclaimed, reclaimed.c.source_id == StockInDocumentItem.source_ledger_line_id).where(
        current.inspection_result_no.is_(None), current.source_stock_in_operation_id.is_not(None),
    )
    return union_all(direct, returned, processed, restored).subquery()


def discover_material(session, *, request_no=None, move_no=None):
    if (request_no is None) == (move_no is None):
        raise ValueError("Discover one material document")
    if request_no is not None:
        row = found(session, MaterialRequest, request_no)
        return MaterialBinding((row.target_task_id,), (DocumentKey("material_request", row.no),))
    head = found(session, MaterialMove, move_no)
    links = select(MaterialMoveLine.target_task_id, StockInOperation.task_id).outerjoin_from(
        MaterialMoveLine, StockInOperation, StockInOperation.id == MaterialMoveLine.source_stock_in_operation_id,
    ).where(MaterialMoveLine.move_no == head.no).distinct()
    task_ids = {task_id for pair in session.execute(links) for task_id in pair if task_id is not None}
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
        balance_id.in_(tuple(needs)), source.remaining_quantity > 0,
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
            remaining[number] = credit.remaining_quantity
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
            raise DomainError("material_quantity_insufficient", "物料数量不足，请刷新后重试", status_code=409)
        result[key] = tuple(shares)
    return result


def material_outcome(kind, number, quantity, state):
    return {"data": {"record_kind": kind, "record_no": number, "quantity": quantity, "state": state}}
