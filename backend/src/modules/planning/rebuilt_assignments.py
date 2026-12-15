"""One worker, one process, immediate delivery; repairs are separate execution facts."""

from collections import defaultdict

from domain import permissions as p
from domain.execution_rules import (
    expected_inputs,
    require_prior_processes,
    require_processing_step,
)
from domain.material_posting import PostingBatch
from sqlalchemy import func, select

from modules.errors import DomainError
from modules.organization.planning_catalog import (
    require_workshop_process,
    require_workshop_worker,
    worker_reference,
)
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    AssignmentItem,
    InspectionResult,
    OperationTask,
    ProcessingRecord,
    Repair,
    RepairItem,
    RepairSource,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialHandoff,
    MaterialHandoffLine,
)
from modules.planning.rebuilt_execution_facts import (
    execution_rows,
    fact_values,
    found,
    live_sources,
    operation_key,
    require_full_sources,
    selected_sources,
    stock_rows,
)
from modules.planning.rebuilt_execution_materials import move_sources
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


def _require_staff(session, actor, task, process_code, worker_code):
    worker = worker_reference(session, worker_code, lock=True)
    require_task_access(session, actor, task, p.GRIND_ASSIGN, workshop_code=worker["workshop_code"])
    require_workshop_worker(session, worker["workshop_code"], worker_code)
    require_workshop_process(session, worker["workshop_code"], process_code)


def _require_capacity(session, task, step_no, quantity):
    used = session.scalar(select(func.coalesce(func.sum(Assignment.quantity), 0)).where(
        Assignment.task_id == task.id, Assignment.step_no.is_not_distinct_from(step_no),
    ))
    if int(used) + quantity > task.task_quantity:
        raise DomainError("assignment_quantity_exceeded", "本步骤累计派工数量超过任务数量", status_code=409)


def create_assignment(session, journal, actor, config, payload):
    task = found(session, OperationTask, config.task.id)
    if task.department_code == "qc":
        raise DomainError("assignment_qc_task_denied", "QC任务通过整单派检办理")
    require_processing_step(config.steps, payload.step_no, payload.process_code)
    _require_staff(session, actor, task, payload.process_code, payload.worker_code)
    _require_capacity(session, task, payload.step_no, payload.quantity)
    components = config.assembly_inputs(payload.step_no)
    expected = expected_inputs(payload.quantity, task.item_code, components)
    sources = selected_sources(session, payload.sources)
    stocks = stock_rows(session, [source.balance.stock_id for source in sources])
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
        require_prior_processes(config.steps, payload.step_no, spec.completed_processes)
        actual[stock.item_code] += source.quantity
        targets.append(operation_key(balance, current_step_no=payload.step_no, processing_worker_code=payload.worker_code,
                                     work_status="processing"))
    if dict(actual) != expected:
        raise DomainError("assignment_inputs_mismatch", "实际投入物料及数量必须与本次加工或组装BOM一致")
    identity = StockIdentity(task.product_code, task.version, task.edition, task.item_code)
    output_stock_id = ensure_stock_identities(session, [identity])[identity]
    number = f"A-{journal.no}"
    session.add(Assignment(no=number, **fact_values(journal, actor), task_id=task.id,
                           processing_route_id=task.processing_route_id, process_code=payload.process_code,
                           step_no=payload.step_no, worker_code=payload.worker_code, output_stock_id=output_stock_id,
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


def repair_receipt_sources(session, result, assignment):
    record = found(session, ProcessingRecord, result.processing_record_no)
    if record.assignment_no != assignment.no or result.repair_quantity <= 0:
        raise DomainError("repair_result_invalid", "本次结果没有属于原派工单的返修料")
    if result.quality_assignment_no is None:
        return live_sources(session, result.created_ledger_no, task_id=assignment.task_id,
                            stock_id=assignment.output_stock_id, quality_status="repair")
    handoffs = tuple(session.scalars(select(MaterialHandoff).join(
        MaterialHandoffLine, MaterialHandoffLine.handoff_no == MaterialHandoff.no,
    ).where(MaterialHandoffLine.inspection_result_no == result.no,
            MaterialHandoffLine.result_type == "repair", MaterialHandoff.handoff_type == "repair_transfer").distinct()))
    if len(handoffs) != 1 or handoffs[0].received_at is None:
        raise DomainError("repair_receipt_required", "返修料须先由生产方全数确认接收", status_code=409)
    return live_sources(session, handoffs[0].received_ledger_no, task_id=assignment.task_id,
                        stock_id=assignment.output_stock_id, quality_status="repair")


def create_repair(session, journal, actor, binding, config, payload):
    result = found(session, InspectionResult, binding.result_no)
    assignment, _, task = execution_rows(session, binding)
    require_assignment_access(session, actor, task, assignment, p.GRIND_ASSIGN)
    _require_staff(session, actor, task, assignment.process_code, payload.worker_code)
    if session.scalar(select(Repair.no).where(Repair.source_inspection_result_no == result.no)):
        raise DomainError("repair_already_created", "本次返修判定已开单", status_code=409)
    sources = selected_sources(session, payload.sources)
    available = repair_receipt_sources(session, result, assignment)
    if ({source.source_ledger_line_id: source.quantity for source in sources}
            != {source.source_ledger_line_id: source.quantity for source in available}):
        raise DomainError("repair_sources_incomplete", "须一次使用本次结果已接收的全部返修主料")
    require_full_sources(sources, result.repair_quantity)
    for source in sources:
        balance = source.balance
        if (balance.department_code != task.department_code or balance.work_status != "pending_repair"
                or balance.processing_worker_code is not None or balance.inspection_worker_code is not None
                or balance.current_step_no != assignment.step_no):
            raise DomainError("repair_source_not_ready", "返修料尚未由生产方接收或已交给其他工人")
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
    session.add(Repair(no=number, **fact_values(journal, actor), assignment_no=assignment.no,
                       source_inspection_result_no=result.no, worker_code=payload.worker_code, quantity=result.repair_quantity))
    session.flush()
    per_balance = defaultdict(int)
    for source in sources:
        per_balance[source.balance.id] += source.quantity
    session.add_all([RepairSource(repair_no=number, line_no=index, source_stock_in_operation_id=balance_id,
                                 quantity=quantity)
                     for index, (balance_id, quantity) in enumerate(sorted(per_balance.items()), 1)])
    session.add_all([RepairItem(repair_no=number, line_no=index, stock_id=item.stock_id, quantity=item.quantity)
                     for index, item in enumerate(payload.extra_items, 1)])
    targets = [operation_key(source.balance, current_step_no=assignment.step_no,
                             processing_worker_code=payload.worker_code, work_status="processing") for source in sources]
    lines, _ = move_sources(sources, targets)
    journal.post(PostingBatch(materials=lines))
    return outcome("repair", number, task.id, result.repair_quantity)
