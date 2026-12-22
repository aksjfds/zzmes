"""One worker, one process, immediate delivery; repairs are separate execution facts."""

from collections import defaultdict
from dataclasses import replace

from domain import permissions as p
from domain.execution_rules import (
    expected_inputs,
    require_member,
)
from domain.material_posting import PostingBatch
from sqlalchemy import func, select

from modules.errors import DomainError
from modules.organization.planning_catalog import (
    require_assignment_staff,
    worker_reference,
)
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    AssignmentItem,
    InspectionResult,
    OperationTask,
    Repair,
    RepairItem,
    RepairSource,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    StockInOperation,
    StockProgressProcess,
)
from modules.planning.rebuilt_execution_facts import (
    execution_rows,
    fact_values,
    found,
    live_sources,
    operation_key,
    stock_rows,
)
from modules.planning.rebuilt_execution_materials import move_sources
from modules.planning.rebuilt_material_facts import fifo_groups
from modules.planning.rebuilt_operation_access import (
    require_assignment_access,
    require_task_access,
)
from modules.planning.rebuilt_stock_progress import (
    StockIdentity,
    ensure_stock_identities,
    read_stock_progress,
)


def outcome(kind, number, task_id, quantity):
    return {"record_kind": kind, "record_no": number, "task_id": task_id, "quantity": quantity}


def _require_staff(session, actor, task, process_code, worker_code, permission):
    worker = worker_reference(session, worker_code, lock=True)
    require_task_access(session, actor, task, permission, workshop_code=worker["workshop_code"])
    require_assignment_staff(session, task.department_code, worker, process_code)


def _require_capacity(session, task, process_code, quantity):
    used = session.scalar(select(func.coalesce(func.sum(Assignment.quantity), 0)).where(
        Assignment.task_id == task.id, Assignment.process_code == process_code if task.process_set_id else True,
    ))
    if int(used) + quantity > task.task_quantity:
        raise DomainError("assignment_quantity_exceeded", "本工艺累计派工数量超过任务数量", status_code=409)


def _require_initial_capacity(session, task, initial):
    if not task.process_set_id or not initial:
        return
    # Count an assembly once regardless of the quantities and number of BOM inputs.
    started = select(func.coalesce(
        func.max(Assignment.quantity).filter(AssignmentItem.unit_usage.is_not(None)),
        func.sum(AssignmentItem.quantity),
    ).label("quantity")).select_from(Assignment).join(
        AssignmentItem, AssignmentItem.assignment_no == Assignment.no,
    ).join(StockInOperation, StockInOperation.id == AssignmentItem.source_stock_in_operation_id).where(
        Assignment.task_id == task.id,
        ~select(StockProgressProcess.progress_id).where(
            StockProgressProcess.progress_id == StockInOperation.progress_id,
        ).exists(),
    ).group_by(Assignment.no).subquery()
    used = session.scalar(select(func.coalesce(func.sum(started.c.quantity), 0)))
    if used + initial > task.task_quantity:
        raise DomainError("assignment_quantity_exceeded", "首次加工累计派工不能超过任务数量", status_code=409)


def create_assignment(session, journal, actor, config, payload):
    task = found(session, OperationTask, config.task.id)
    if task.operation_node_code == "OP-BUY":
        raise DomainError("purchase_assignment_denied", "外购入库由仓库部登记，无需派工")
    if task.department_code == "qc":
        raise DomainError("assignment_qc_task_denied", "请在送检单中派检")
    _require_staff(session, actor, task, payload.process_code, payload.worker_code, p.GRIND_ASSIGN)
    config.require_dispatch_process(session, payload.process_code)
    _require_capacity(session, task, payload.process_code, payload.quantity)
    inputs = {item.stock_in_operation_id: item.quantity for item in payload.materials}
    if len(inputs) != len(payload.materials):
        raise DomainError("duplicate_material", "同一物料请合并填写")
    groups = fifo_groups(session, {key: (key, value) for key, value in inputs.items()}, "operation")
    sources = tuple(source for group in groups.values() for source in group)
    stocks = stock_rows(session, [source.balance.stock_id for source in sources])
    components = config.assembly_inputs(stocks[sources[0].balance.stock_id].item_code)
    expected = expected_inputs(payload.quantity, task.item_code, components)
    progresses = read_stock_progress(session, [source.balance.progress_id for source in sources])
    actual = defaultdict(int)
    targets = []
    for source in sources:
        balance, stock = source.balance, stocks[source.balance.stock_id]
        spec = progresses[balance.progress_id]
        if (balance.task_id != task.id or balance.department_code != task.department_code
                or balance.work_status != "idle" or balance.quality_status not in {"passed", "unclassified"}
                or balance.processing_worker_code is not None or balance.inspection_worker_code is not None
                or (stock.product_code, stock.version, stock.edition) != (task.product_code, task.version, task.edition)
                or (spec.completed_processes and spec.process_task_id != task.id)):
            raise DomainError("assignment_source_denied", "只能派工本任务内空闲、无人持有且非返修/报废的物料")
        if task.node_code in spec.completed_operations:
            raise DomainError("assignment_operation_completed", "该份物料已完成本工序")
        require_member(config.members, payload.process_code, spec.completed_processes)
        actual[stock.item_code] += source.quantity
        targets.append(operation_key(balance, processing_worker_code=payload.worker_code,
                                     work_status="processing"))
    if dict(actual) != expected:
        raise DomainError("assignment_inputs_mismatch", "实际投入物料及数量必须与本次加工或组装BOM一致")
    initial = payload.quantity if components else sum(
        source.quantity for source in sources if not progresses[source.balance.progress_id].completed_processes
    )
    _require_initial_capacity(session, task, initial)
    identity = StockIdentity(task.product_code, task.version, task.edition, task.item_code)
    output_stock_id = ensure_stock_identities(session, [identity])[identity]
    number = f"A-{journal.no}"
    session.add(Assignment(no=number, **fact_values(journal, actor), task_id=task.id,
                           process_set_id=task.process_set_id, process_code=payload.process_code,
                           worker_code=payload.worker_code, output_stock_id=output_stock_id,
                           quantity=payload.quantity))
    journal.record("assignment", number)
    session.flush()
    per_balance = defaultdict(int)
    for source in sources:
        per_balance[source.balance.id] += source.quantity
    usages = {child.item_code: child.usage_quantity for child in components}
    balances = {source.balance.id: source.balance for source in sources}
    session.add_all([AssignmentItem(
        assignment_no=number, line_no=index, source_stock_in_operation_id=balance_id, quantity=quantity,
        unit_usage=usages.get(stocks[balances[balance_id].stock_id].item_code),
    ) for index, (balance_id, quantity) in enumerate(sorted(per_balance.items()), 1)])
    lines, _ = move_sources(sources, targets)
    journal.post(PostingBatch(materials=lines))
    return outcome("assignment", number, task.id, payload.quantity)


def repair_receipt_sources(session, result):
    if result.repair_quantity <= 0:
        raise DomainError("repair_result_invalid", "本次结果没有返修料")
    if result.quality_assignment_no is None:
        return live_sources(session, result.created_ledger_no, task_id=result.task_id,
                            stock_id=result.stock_id, quality_status="repair")
    handoffs = tuple(session.scalars(select(MaterialMove).join(
        MaterialMoveLine, MaterialMoveLine.move_no == MaterialMove.no,
    ).where(MaterialMoveLine.inspection_result_no == result.no,
            MaterialMoveLine.result_type == "repair", MaterialMove.move_type == "repair_transfer").distinct()))
    if len(handoffs) != 1 or handoffs[0].received_at is None:
        raise DomainError("repair_receipt_required", "返修料须先由生产方确认接收", status_code=409)
    return live_sources(session, handoffs[0].received_ledger_no, task_id=result.task_id,
                        stock_id=result.stock_id, quality_status="repair")


def create_repair(session, journal, actor, binding, config, payload):
    result = found(session, InspectionResult, binding.result_no)
    assignment, _, task = execution_rows(session, binding)
    if assignment:
        require_assignment_access(session, actor, task, assignment, p.REPAIR_ASSIGN)
        if payload.process_code and payload.process_code != assignment.process_code:
            raise DomainError("repair_process_mismatch", "过程返修必须使用原工艺")
        process_code = assignment.process_code
    elif payload.process_code:
        process_code = payload.process_code
    else:
        raise DomainError("repair_process_required", "主流程返修请选择实际返修工艺")
    _require_staff(session, actor, task, process_code, payload.worker_code, p.REPAIR_ASSIGN)
    available = repair_receipt_sources(session, result)
    quantity = payload.quantity
    if (assignment and quantity != sum(row.quantity for row in available)) or quantity > result.repair_quantity:
        raise DomainError("repair_sources_incomplete", "过程返修须整单办理，主流程返修不能超量")
    sources = []
    remaining = quantity
    for row in available:
        balance = row.balance
        if (balance.department_code != task.department_code or balance.work_status != "pending_repair"
                or balance.processing_worker_code is not None or balance.inspection_worker_code is not None):
            raise DomainError("repair_source_not_ready", "返修料尚未接收或已被使用")
        take = min(remaining, row.quantity)
        sources.append(replace(row, quantity=take))
        remaining -= take
        if not remaining:
            break
    if remaining:
        raise DomainError("repair_quantity_exceeded", "可返修数量不足", status_code=409)
    extra_stocks = stock_rows(session, [item.stock_id for item in payload.extra_items])
    for item in payload.extra_items:
        stock = extra_stocks.get(item.stock_id)
        if stock is None or (stock.product_code, stock.version, stock.edition) != (
            task.product_code, task.version, task.edition,
        ):
            raise DomainError("repair_extra_item_invalid", "额外配件须属于本产品版本版号")
        # Actual part membership is supplied from the protected engineering configuration.
        if stock.item_code not in config.part_codes:
            raise DomainError("repair_extra_item_invalid", "返修额外投入只能记录实际配件")
    number = f"R-{journal.no}"
    journal.record("repair", number)
    session.add(Repair(no=number, **fact_values(journal, actor), assignment_no=binding.assignment_no,
                       task_id=task.id, output_stock_id=result.stock_id, process_code=process_code,
                       source_inspection_result_no=result.no, worker_code=payload.worker_code, quantity=quantity))
    session.flush()
    per_balance = defaultdict(int)
    for source in sources:
        per_balance[source.balance.id] += source.quantity
    session.add_all([RepairSource(repair_no=number, line_no=index, source_stock_in_operation_id=balance_id,
                                 quantity=quantity)
                     for index, (balance_id, quantity) in enumerate(sorted(per_balance.items()), 1)])
    session.add_all([RepairItem(repair_no=number, line_no=index, stock_id=item.stock_id, quantity=item.quantity)
                     for index, item in enumerate(payload.extra_items, 1)])
    targets = [operation_key(source.balance, processing_worker_code=payload.worker_code, work_status="processing") for source in sources]
    lines, _ = move_sources(sources, targets)
    journal.post(PostingBatch(materials=lines))
    return outcome("repair", number, task.id, quantity)
