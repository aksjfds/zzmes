"""Transfer stock to the document on creation and post to its destination on confirmation."""

from dataclasses import replace

from domain import permissions as p
from domain.material_moves import (
    entering_production,
    handoff_state,
    require_sent,
    require_warehouse_purpose,
)
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.rebuilt_document_stock import document_shares, move_to_document
from modules.planning.rebuilt_receipts import receipt_batch
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    MaterialRequest,
    MaterialRequestItem,
)
from modules.planning.rebuilt_execution_facts import fact_values, sent_fact_values, found
from modules.planning.rebuilt_material_facts import (
    move_lines,
    material_outcome,
    pending_reclaims,
    remaining_request_quantities,
    request_items,
    require_warehouse_access,
    require_warehouse_accesses,
    fifo_groups,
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


def create_material_request(session, journal, actor, payload, policy):
    task = found(session, OperationTask, payload.target_task_id)
    require_task_access(session, actor, task, p.REQUEST_CREATE)
    require_warehouse_purpose(payload.warehouse_code, "material")
    ids = [item.stock_in_warehouse_id for item in payload.items]
    if len(set(ids)) != len(ids):
        raise DomainError("request_stock_duplicate", "同一在仓明细请合并为一项申请")
    stocks = warehouse_stocks(session, ids)
    progress = read_stock_progress(session, [row.progress_id for row, _ in stocks.values()])
    reclaimed = {row.id for row, _ in stocks.values() if progress[row.progress_id].freeze_task_id is not None}
    pending = pending_reclaims(session, reclaimed)
    remaining = remaining_request_quantities(session, task, policy) if len(reclaimed) < len(stocks) else {}
    requested = {}
    for item in payload.items:
        balance, stock = stocks[item.stock_in_warehouse_id]
        if balance.warehouse_code != payload.warehouse_code:
            raise DomainError("request_one_warehouse_required", "一张申请只能使用一个来源仓位")
        policy.request(stock, progress[balance.progress_id], task)
        if balance.quality_status != "passed" or item.quantity > balance.quantity:
            raise DomainError("request_stock_unavailable", "只能申请足量合格在仓物料", status_code=409)
        if balance.id in reclaimed:
            available = max(0, balance.quantity - pending.get(balance.id, 0))
            if item.quantity > available:
                raise DomainError("reclaim_quantity_exceeded", f"该批转仓物料还可领回 {available} 件", status_code=409)
            continue
        code = stock.item_code
        requested[code] = requested.get(code, 0) + item.quantity
        available = remaining.get(code, 0)
        if requested[code] > available:
            raise DomainError("request_quantity_exceeded", f"{code} 超出工序任务领料上限，还可申请 {available} 件",
                              status_code=409)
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


def create_outbound_handoff(session, journal, actor, payload, policy):
    request = found(session, MaterialRequest, payload.request_no)
    source_bin = require_warehouse_access(session, actor, request.warehouse_code, p.REQUEST_TICKET)
    require_warehouse_purpose(source_bin.code, "material")
    if session.scalar(select(MaterialMove.no).where(MaterialMove.request_no == request.no)):
        raise DomainError("request_already_ticketed", "该申请已发料，请勿重复开单", status_code=409)
    items = request_items(session, request.no)
    quantities = {item.id: item.quantity for item in items}
    if payload.items is not None:
        actual = {item.request_item_id: item.quantity for item in payload.items}
        if len(actual) != len(payload.items) or actual.keys() != quantities.keys():
            raise DomainError("request_items_invalid", "发料明细与申请不符，请刷新后重试")
        for key, quantity in actual.items():
            if quantity > quantities[key]:
                raise DomainError("issue_quantity_exceeded", f"发料数不能超过申请数 {quantities[key]} 件")
        quantities = actual
    stocks = warehouse_stocks(session, [item.stock_in_warehouse_id for item in items])
    progress = read_stock_progress(session, [balance.progress_id for balance, _ in stocks.values()])
    task = found(session, OperationTask, request.target_task_id)
    # 少发后可能已有新申请。旧单取消再开时，只允许发出任务剩余额度。
    available = remaining_request_quantities(session, task, policy, issued_only=True)
    specs = {}
    for item in items:
        balance, stock = stocks[item.stock_in_warehouse_id]
        if balance.warehouse_code != request.warehouse_code or balance.quality_status != "passed":
            raise DomainError("request_stock_changed", "领料来源仓位或质量状态不符")
        spec = progress[balance.progress_id]
        policy.request(stock, spec, task)
        quantity = quantities[item.id]
        if quantity > balance.quantity:
            raise DomainError("issue_stock_insufficient", f"{stock.item_code} 库存仅剩 {balance.quantity} 件", status_code=409)
        if spec.freeze_task_id is None:
            remaining = available.get(stock.item_code, 0)
            if quantity > remaining:
                raise DomainError("issue_task_exceeded", f"{stock.item_code} 还可发料 {remaining} 件", status_code=409)
            available[stock.item_code] = remaining - quantity
        specs[item.id] = replace(spec, freeze_task_id=None) if spec.freeze_task_id is not None else entering_production(spec)
    progress_ids = reuse_stock_progress(session, specs.values())
    number = f"PICK-{journal.no}"
    journal.record("material_move", number)
    session.add(MaterialMove(no=number, **sent_fact_values(journal, actor), move_type="requisition",
                                request_no=request.no,
                                from_department_code=source_bin.department_code, to_department_code=task.department_code))
    session.flush()
    lines = [MaterialMoveLine(
        move_no=number, line_no=item.line_no, stock_id=stocks[item.stock_in_warehouse_id][0].stock_id,
        target_stock_id=stocks[item.stock_in_warehouse_id][0].stock_id,
        source_stock_in_warehouse_id=item.stock_in_warehouse_id, target_task_id=task.id,
        target_progress_id=progress_ids[specs[item.id]],
        quantity=quantities[item.id], request_item_id=item.id,
    ) for item in items]
    session.add_all(lines)
    session.flush()
    groups = fifo_groups(session, {
        line.id: (line.source_stock_in_warehouse_id, line.quantity) for line in lines
    })
    move_to_document(session, journal, [(line, groups[line.id]) for line in lines])
    return material_outcome("material_move", number, sum(line.quantity for line in lines), "pending")


def require_document_receiver(session, actor, head, lines):
    permission = p.ORDINARY_RECEIVE[head.move_type]
    require_department_operation(actor, head.to_department_code, permission)
    codes = {line.target_warehouse_code for line in lines if line.target_warehouse_code}
    require_warehouse_accesses(session, actor, codes, permission)
    ids = {line.target_task_id for line in lines if line.target_task_id}
    if ids:
        tasks = session.scalars(select(OperationTask).where(OperationTask.id.in_(ids))
                                .execution_options(populate_existing=True)).all()
        if len(tasks) != len(ids):
            raise DomainError("execution_record_missing", "作业单据不存在", status_code=404)
        for task in tasks:
            require_task_access(session, actor, task, permission)


def receive_handoff(session, journal, actor, number, payload):
    head = found(session, MaterialMove, number)
    if head.move_type not in {"requisition", "operation_transfer", "warehouse_in", "scrap_in"}:
        raise DomainError("document_kind_invalid", "请使用对应的质检单据办理")
    require_sent(head)
    if head.received_at is not None:
        raise DomainError("document_confirmed", "单据已经确认", status_code=409)
    lines = move_lines(session, number)
    require_document_receiver(session, actor, head, lines)
    shares = document_shares(session, head, lines=lines)
    targets = []
    for share in shares:
        line = share.line
        quality = share.balance.quality_status
        if line.target_task_id is not None:
            targets.append(OperationKey(line.target_stock_id, line.target_task_id, head.to_department_code,
                                        line.target_progress_id, None, None, "idle", quality))
        else:
            targets.append(WarehouseKey(line.target_stock_id, line.target_warehouse_code, line.target_progress_id, quality))
    batch, received, note = receipt_batch(
        payload, [s.line.line_no for s in shares], shares, targets, [s.item_id for s in shares],
    )
    journal.record("material_move", number, receipt_note=note)
    journal.post(batch)
    head.received_by, head.received_at, head.received_ledger_no = actor.actor_id, journal.operated_at, journal.no
    return material_outcome("material_move", number, received, handoff_state(head))
