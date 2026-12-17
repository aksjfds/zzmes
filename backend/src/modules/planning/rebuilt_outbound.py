"""Reserve the full document on creation and post to its destination on confirmation."""

from domain import permissions as p
from domain.material_moves import (
    entering_production,
    handoff_state,
    require_sent,
    require_totals,
    require_warehouse_purpose,
)
from domain.material_posting import PostingBatch, ReservationCreate
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.rebuilt_receipts import receipt_batch
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    MaterialRequest,
    MaterialRequestItem,
)
from modules.planning.rebuilt_execution_facts import fact_values, found
from modules.planning.rebuilt_material_facts import (
    move_lines,
    material_outcome,
    request_items,
    require_warehouse_access,
    reserved_handoff_sources,
    warehouse_source_groups,
    warehouse_stocks,
)
from modules.planning.rebuilt_operation_access import (
    require_department_operation,
    require_task_access,
)
from modules.planning.rebuilt_stock_keys import OperationKey, WarehouseKey
from modules.planning.rebuilt_stock_progress import (
    read_stock_progress,
    reuse_stock_progress,
)


def create_material_request(session, journal, actor, payload, validate_route):
    task = found(session, OperationTask, payload.target_task_id)
    require_task_access(session, actor, task, p.REQUEST_CREATE)
    require_warehouse_purpose(payload.warehouse_code, "material")
    ids = [item.stock_in_warehouse_id for item in payload.items]
    if len(set(ids)) != len(ids):
        raise DomainError("request_stock_duplicate", "同一在仓明细请合并为一项申请")
    stocks = warehouse_stocks(session, ids)
    progress = read_stock_progress(session, [row.progress_id for row, _ in stocks.values()])
    for item in payload.items:
        balance, stock = stocks[item.stock_in_warehouse_id]
        if balance.warehouse_code != payload.warehouse_code:
            raise DomainError("request_one_warehouse_required", "一张申请只能使用一个来源仓位")
        validate_route(stock, progress[balance.progress_id], task)
        if balance.quality_status != "passed" or item.quantity > balance.quantity - balance.reserved_quantity:
            raise DomainError("request_stock_unavailable", "只能申请足量合格在仓物料", status_code=409)
    number = f"MR-{journal.no}"
    journal.record("material_request", number)
    session.add(MaterialRequest(no=number, **fact_values(journal, actor),
                               warehouse_code=payload.warehouse_code, target_task_id=task.id))
    session.flush()
    session.add_all([MaterialRequestItem(request_no=number, line_no=index,
                                        stock_in_warehouse_id=item.stock_in_warehouse_id, quantity=item.quantity)
                     for index, item in enumerate(payload.items, 1)])
    session.flush()
    return material_outcome("material_request", number, sum(item.quantity for item in payload.items), "pending")


def create_outbound_handoff(session, journal, actor, payload, validate_route):
    request = found(session, MaterialRequest, payload.request_no)
    source_bin = require_warehouse_access(session, actor, request.warehouse_code, p.REQUEST_TICKET)
    require_warehouse_purpose(source_bin.code, "material")
    if session.scalar(select(MaterialMove.no).where(MaterialMove.request_no == request.no)):
        raise DomainError("request_already_ticketed", "本申请已整单生成交接", status_code=409)
    items = request_items(session, request.no)
    chosen = {item.request_item_id: item for item in payload.items}
    if len(chosen) != len(payload.items):
        raise DomainError("request_item_duplicate", "申请项不能重复")
    require_totals({item.id: item.quantity for item in items},
                   {key: sum(source.quantity for source in item.sources) for key, item in chosen.items()})
    stocks = warehouse_stocks(session, [item.stock_in_warehouse_id for item in items])
    progress = read_stock_progress(session, [balance.progress_id for balance, _ in stocks.values()])
    task = found(session, OperationTask, request.target_task_id)
    specs = {}
    for item in items:
        balance, stock = stocks[item.stock_in_warehouse_id]
        if balance.warehouse_code != request.warehouse_code or balance.quality_status != "passed":
            raise DomainError("request_stock_changed", "领料来源仓位或质量状态不符")
        validate_route(stock, progress[balance.progress_id], task)
        specs[item.id] = entering_production(progress[balance.progress_id])
    progress_ids = reuse_stock_progress(session, specs.values())
    number = f"PICK-{journal.no}"
    journal.record("material_move", number)
    session.add(MaterialMove(no=number, **fact_values(journal, actor), move_type="requisition",
                                request_no=request.no,
                                from_department_code=source_bin.department_code, to_department_code=task.department_code))
    session.flush()
    lines = [MaterialMoveLine(
        move_no=number, line_no=item.line_no, stock_id=stocks[item.stock_in_warehouse_id][0].stock_id,
        target_stock_id=stocks[item.stock_in_warehouse_id][0].stock_id,
        source_stock_in_warehouse_id=item.stock_in_warehouse_id, target_task_id=task.id,
        target_progress_id=progress_ids[specs[item.id]],
        quantity=item.quantity, request_item_id=item.id,
    ) for item in items]
    session.add_all(lines)
    session.flush()
    groups = warehouse_source_groups(session, {
        line.id: (line.source_stock_in_warehouse_id, chosen[line.request_item_id].sources) for line in lines
    })
    reservations = []
    for line in lines:
        reservations.extend(ReservationCreate(line.id, source.source, source.quantity) for source in groups[line.id])
    journal.post(PostingBatch(reservations=tuple(reservations)))
    return material_outcome("material_move", number, sum(line.quantity for line in lines), "unsent")


def require_document_receiver(session, actor, head, lines):
    require_department_operation(actor, head.to_department_code, p.HANDOFF_RECEIVE)
    for code in sorted({line.target_warehouse_code for line in lines if line.target_warehouse_code}):
        require_warehouse_access(session, actor, code, p.HANDOFF_RECEIVE)
    for task_id in sorted({line.target_task_id for line in lines if line.target_task_id}):
        require_task_access(session, actor, found(session, OperationTask, task_id), p.HANDOFF_RECEIVE)


def receive_handoff(session, journal, actor, number, payload):
    head = found(session, MaterialMove, number)
    if head.move_type not in {"requisition", "operation_transfer", "warehouse_in", "scrap_in"}:
        raise DomainError("document_kind_invalid", "请使用对应的质检单据办理")
    require_sent(head)
    if head.received_at is not None:
        raise DomainError("document_confirmed", "单据已经确认", status_code=409)
    lines = move_lines(session, number)
    require_document_receiver(session, actor, head, lines)
    pairs, releases = reserved_handoff_sources(session, lines)
    targets = [
        OperationKey(line.target_stock_id, line.target_task_id, head.to_department_code,
                     line.target_progress_id, None, None, "idle", source.balance.quality_status)
        if line.target_task_id is not None else
        WarehouseKey(line.target_stock_id, line.target_warehouse_code, line.target_progress_id, source.balance.quality_status)
        for line, source in pairs
    ]
    batch, received, note = receipt_batch(
        payload, [line.line_no for line, _ in pairs], [source for _, source in pairs], targets, releases,
    )
    journal.record("material_move", number, receipt_note=note)
    journal.post(batch)
    head.received_by, head.received_at, head.received_ledger_no = actor.actor_id, journal.operated_at, journal.no
    return material_outcome("material_move", number, received, handoff_state(head))
