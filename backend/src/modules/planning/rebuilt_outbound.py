"""One warehouse request, whole reservation, dispatch and receipt."""

from domain import permissions as p
from domain.material_handoffs import (
    entering_production,
    handoff_state,
    require_totals,
    require_warehouse_purpose,
)
from domain.material_posting import PostingBatch, ReservationCreate
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    MaterialHandoff,
    MaterialHandoffLine,
    MaterialRequest,
    MaterialRequestItem,
)
from modules.planning.rebuilt_execution_facts import fact_values, found
from modules.planning.rebuilt_execution_materials import move_sources
from modules.planning.rebuilt_inbound import require_source_handoff_access
from modules.planning.rebuilt_material_facts import (
    handoff_lines,
    material_outcome,
    request_items,
    require_warehouse_access,
    reserved_handoff_sources,
    transit_handoff_sources,
    warehouse_source_groups,
    warehouse_stocks,
)
from modules.planning.rebuilt_operation_access import (
    require_department_operation,
    require_task_access,
)
from modules.planning.rebuilt_stock_keys import OperationKey, TransitKey, WarehouseKey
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
    if session.scalar(select(MaterialHandoff.no).where(MaterialHandoff.request_no == request.no)):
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
    number = f"H-{journal.no}"
    journal.record("material_handoff", number)
    session.add(MaterialHandoff(no=number, **fact_values(journal, actor), handoff_type="requisition",
                                transfer_mode="transit", request_no=request.no,
                                from_department_code=source_bin.department_code, to_department_code=task.department_code))
    session.flush()
    lines = [MaterialHandoffLine(
        handoff_no=number, line_no=item.line_no, stock_id=stocks[item.stock_in_warehouse_id][0].stock_id,
        target_stock_id=stocks[item.stock_in_warehouse_id][0].stock_id,
        source_stock_in_warehouse_id=item.stock_in_warehouse_id, target_task_id=task.id,
        target_step_no=None, target_progress_id=progress_ids[specs[item.id]],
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
    return material_outcome("material_handoff", number, sum(line.quantity for line in lines), "pending")


def _require_transit_handoff(head):
    if head.transfer_mode != "transit" or head.handoff_type not in {
        "requisition", "operation_transfer", "warehouse_in", "scrap_in",
    }:
        raise DomainError("transit_handoff_required", "此入口只办理领料、相邻任务移料及送仓在途交接")


def _access(session, actor, head, lines, *, receiving):
    permission = p.HANDOFF_RECEIVE if receiving else p.HANDOFF_CONFIRM
    require_department_operation(actor, head.to_department_code if receiving else head.from_department_code, permission)
    task_ids = set()
    warehouse_sources = warehouse_stocks(session, {
        line.source_stock_in_warehouse_id for line in lines if line.source_stock_in_warehouse_id is not None
    }) if not receiving else {}
    bins, operation_lines = set(), []
    for line in lines:
        if receiving:
            if line.target_warehouse_code is not None:
                bins.add(line.target_warehouse_code)
            else:
                task_ids.add(line.target_task_id)
        elif line.source_stock_in_warehouse_id is not None:
            bins.add(warehouse_sources[line.source_stock_in_warehouse_id][0].warehouse_code)
        else:
            # Internal QC retains the original production task but QC is the actual custodian.
            operation_lines.append(line)
    for code in sorted(bins):
        require_warehouse_access(session, actor, code, permission)
    if operation_lines:
        require_source_handoff_access(session, actor, operation_lines, permission)
    for task_id in sorted(task_ids):
        require_task_access(session, actor, found(session, OperationTask, task_id), permission)


def issue_handoff(session, journal, actor, number):
    head = found(session, MaterialHandoff, number)
    _require_transit_handoff(head)
    if head.confirmed_at is not None or head.received_at is not None:
        raise DomainError("handoff_already_issued", "交接已发出或接收", status_code=409)
    lines = handoff_lines(session, number)
    _access(session, actor, head, lines, receiving=False)
    pairs, releases = reserved_handoff_sources(session, lines)
    targets = []
    for line, source in pairs:
        balance = source.balance
        targets.append(TransitKey(
            line.id, line.stock_id, source.location_type,
            balance.task_id if source.location_type == "operation" else None,
            balance.current_step_no if source.location_type == "operation" else None,
            balance.warehouse_code if source.location_type == "warehouse" else None,
            "operation" if line.target_task_id is not None else "warehouse",
            line.target_task_id, line.target_step_no, line.target_warehouse_code,
            balance.progress_id, balance.quality_status,
        ))
    movements, _ = move_sources([source for _, source in pairs], targets)
    journal.record("material_handoff", number)
    journal.post(PostingBatch(materials=movements, release_reservation_ids=releases))
    head.confirmed_by, head.confirmed_at, head.confirmed_ledger_no = actor.actor_id, journal.operated_at, journal.no
    return material_outcome("material_handoff", number, sum(line.quantity for line in lines), handoff_state(head))


def receive_handoff(session, journal, actor, number):
    head = found(session, MaterialHandoff, number)
    _require_transit_handoff(head)
    if head.confirmed_at is None or head.received_at is not None:
        raise DomainError("handoff_not_receivable", "交接尚未发出或已经接收", status_code=409)
    lines = handoff_lines(session, number)
    _access(session, actor, head, lines, receiving=True)
    pairs = transit_handoff_sources(session, head, lines)
    targets = [
        OperationKey(line.target_stock_id, line.target_task_id, head.to_department_code,
                     line.target_step_no, line.target_progress_id, None, None, "idle", source.balance.quality_status)
        if line.target_task_id is not None else
        WarehouseKey(line.target_stock_id, line.target_warehouse_code, line.target_progress_id, source.balance.quality_status)
        for line, source in pairs
    ]
    movements, _ = move_sources([source for _, source in pairs], targets)
    journal.record("material_handoff", number)
    journal.post(PostingBatch(materials=movements))
    head.received_by, head.received_at, head.received_ledger_no = actor.actor_id, journal.operated_at, journal.no
    return material_outcome("material_handoff", number, sum(line.quantity for line in lines), handoff_state(head))
