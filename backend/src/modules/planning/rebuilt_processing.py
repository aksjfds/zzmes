"""Settle production in the transaction that submits results or opens an inspection."""

from uuid import uuid4

from domain import permissions as p
from domain.execution_rules import (
    InspectionTarget,
    expected_inputs,
    processing_complete,
    require_work_hours,
)
from domain.material_posting import MaterialLine, PostingBatch, ReservationCreate, SourceRef

from modules.errors import DomainError
from modules.organization.planning_catalog import worker_reference
from modules.planning.persistence_rebuilt_execution import (
    Inspection,
    InspectionResult,
    InspectionSource,
    OperationTask,
    ProcessingRecord,
)
from modules.planning.persistence_rebuilt_inventory import Stock, StockInOperation
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_stamp_input import stamp_capacity, stamp_material
from modules.planning.rebuilt_assignments import outcome, repair_receipt_sources
from modules.planning.rebuilt_material_facts import fifo_groups
from modules.planning.rebuilt_execution_facts import (
    execution_rows,
    has_inspection_action,
    fact_values,
    found,
    live_sources,
    operation_key,
    require_full_sources,
    stock_rows,
)
from modules.planning.rebuilt_execution_materials import (
    convert_components,
    move_sources,
)
from modules.planning.rebuilt_operations import OperationRequest, run_operation
from modules.planning.rebuilt_operation_access import require_assignment_access, require_task_access
from modules.planning.rebuilt_stock_keys import OperationKey
from modules.planning.rebuilt_stock_progress import ProgressSpec, read_stock_progress, reuse_stock_progress


def inspection_targets(session, binding, config):
    require_pending_disposition(binding)
    _, repair, _ = execution_rows(session, binding)
    if repair is not None:
        result = found(session, InspectionResult, repair.source_inspection_result_no)
        if result.inspection_no is None:
            return ()
        original = found(session, Inspection, result.inspection_no)
        return (InspectionTarget(original.qc_task_id, original.inspection_type, original.qc_node_code,
                                 original.inspection_workshop_code),)
    return tuple(target for target in config.inspection_targets if target.inspection_type == "process")


def _held_execution(session, assignment, repair, task, config):
    execution = repair or assignment
    sources = live_sources(session, execution.created_ledger_no, task_id=task.id, worker_code=execution.worker_code)
    components = config.components if not repair and any(
        source.balance.stock_id != execution.output_stock_id for source in sources
    ) else ()
    if components:
        stocks = stock_rows(session, [source.balance.stock_id for source in sources])
        quantities = {}
        for source in sources:
            code = stocks[source.balance.stock_id].item_code
            quantities[code] = quantities.get(code, 0) + source.quantity
        if quantities != expected_inputs(assignment.quantity, task.item_code, components):
            raise DomainError("assembly_inputs_incomplete", "本派工单的完整组装投入已变化", status_code=409)
    else:
        require_full_sources(sources, execution.quantity)
        if any(source.balance.stock_id != execution.output_stock_id for source in sources):
            raise DomainError("execution_output_material_invalid", "本单持料与目标物料不一致")
    return sources, bool(components)


def _settle(session, journal, actor, binding, config, payload):
    assignment, repair, task = execution_rows(session, binding)
    execution = repair or assignment
    worker = worker_reference(session, execution.worker_code, lock=True)
    require_work_hours(worker["pay_type"], payload.actual_work_hours)
    sources, assembly = _held_execution(session, assignment, repair, task, config)
    if any(source.balance.work_status != "processing" for source in sources):
        raise DomainError("execution_not_processing", "本单物料已不在加工中", status_code=409)
    if assembly:
        spec = ProgressSpec(assignment.output_stock_id, task.route_id, process_task_id=task.id)
        prior_progress_id = reuse_stock_progress(session, [spec])[spec]
        target = OperationKey(assignment.output_stock_id, task.id, task.department_code,
                              prior_progress_id, execution.worker_code, None, "processing", "unclassified")
        lines = convert_components(sources, target, execution.quantity)
    else:
        prior_ids = {source.balance.progress_id for source in sources}
        prior_progress_id = next(iter(prior_ids)) if len(prior_ids) == 1 else None
        targets = [operation_key(source.balance) for source in sources]
        lines, _ = move_sources(sources, targets)
    record = ProcessingRecord(no=f"P-{journal.no}", **fact_values(journal, actor), assignment_no=binding.assignment_no,
                              repair_no=repair.no if repair else None, prior_progress_id=prior_progress_id,
                              actual_work_hours=payload.actual_work_hours)
    session.add(record)
    journal.record("processing_record", record.no)
    session.flush()
    journal.post(PostingBatch(materials=lines))
    return outcome("processing_record", record.no, task.id, execution.quantity)


def require_pending_disposition(binding):
    if binding.inspection_no or binding.result_no:
        raise DomainError("processing_already_submitted", "本单已送检或录入结果，请刷新", status_code=409)


def submission_sources(session, actor, binding, config, payload, permission):
    assignment, repair, task = execution_rows(session, binding)
    require_assignment_access(session, actor, task, repair or assignment, permission)
    require_pending_disposition(binding)
    record_no = binding.processing_record_no
    if record_no is None:
        # Settlement owns its ledger for reversal. Both postings share the outer request transaction.
        request = OperationRequest(uuid4(), "execution_complete", actor, {
            "assignment_no": binding.assignment_no, "repair_no": binding.repair_no,
            "actual_work_hours": payload.model_dump(mode="json")["actual_work_hours"],
        })
        result = run_operation(session, request, lambda journal:
            _settle(session, journal, actor, binding, config, payload))
        record_no = result["record_no"]
    elif payload.actual_work_hours is not None:
        raise DomainError("hours_already_recorded", "本单已结算工时，请刷新", status_code=409)
    record = found(session, ProcessingRecord, record_no)
    execution = repair or assignment
    sources = live_sources(session, record.created_ledger_no, task_id=task.id,
                           stock_id=execution.output_stock_id, worker_code=execution.worker_code)
    require_full_sources(sources, execution.quantity)
    if any(source.balance.work_status not in {"processing", "pending_transfer"} for source in sources):
        raise DomainError("completed_material_changed", "加工物料状态已变化，请刷新", status_code=409)
    return record, sources


def send_inspection(session, journal, actor, binding, config, payload):
    options = inspection_targets(session, binding, config)
    choices = [target for target in options
               if payload.qc_task_id in (None, target.qc_task_id) and payload.qc_node_code in (None, target.qc_node_code)]
    if len(choices) != 1:
        raise DomainError("inspection_destination_required", "请选择本次加工的质检任务")
    permission = p.REPAIR_RETURN if binding.repair_no else p.GRIND_ISSUE
    record, sources = submission_sources(session, actor, binding, config, payload, permission)
    return _send(session, journal, actor, config.task, choices[0], sources, record.no)


def send_main_inspection(session, journal, actor, config, payload):
    task = found(session, OperationTask, payload.task_id)
    require_task_access(session, actor, task, p.MAIN_INSPECTION)
    target = next((target for target in config.inspection_targets
                   if target.inspection_type == "main" and target.qc_task_id == payload.qc_task_id), None)
    if target is None:
        raise DomainError("inspection_destination_invalid", "请选择主流程指定的质检任务")
    balance = found(session, StockInOperation, payload.balance_id)
    stock = found(session, Stock, balance.stock_id)
    spec = read_stock_progress(session, [balance.progress_id])[balance.progress_id]
    if (balance.task_id != task.id or balance.department_code != task.department_code
            or balance.work_status != "idle" or balance.quality_status != "passed"
            or balance.processing_worker_code or balance.inspection_worker_code or stock.item_code != task.item_code
            or spec.process_task_id != task.id or not processing_complete(config.members, spec.completed_processes)
            or task.node_code in spec.completed_operations):
        raise DomainError("main_inspection_incomplete", "只有本工序全部加工合格的空闲物料可送主流程检验")
    sources = fifo_groups(session, {balance.id: (balance.id, payload.quantity)}, "operation")[balance.id]
    return _send(session, journal, actor, task, target, sources, None)


def _create_inspection(session, journal, actor, task, destination, record_no, number, stock_id, quantity):
    inspection = Inspection(no=number, **fact_values(journal, actor), processing_record_no=record_no,
                            task_id=task.id, stock_id=stock_id,
                            quantity=quantity,
                            qc_task_id=destination.qc_task_id, inspection_type=destination.inspection_type,
                            qc_node_code=destination.qc_node_code, inspection_workshop_code=destination.workshop_code)
    session.add(inspection)
    session.flush()
    return inspection


def _send(session, journal, actor, task, destination, sources, record_no):
    number = f"I-{journal.no}"
    journal.record("inspection", number)
    keys = [operation_key(source.balance, processing_worker_code=None, work_status="pending_inspection")
            for source in sources]
    lines, outputs = move_sources(sources, keys)
    reservations = tuple(
        ReservationCreate(None, SourceRef(local_line_no=credit_no), quantity, inspection_no=number)
        for credit_no, _, quantity in outputs
    )
    inspection = _create_inspection(session, journal, actor, task, destination, record_no, number,
                                    sources[0].balance.stock_id, sum(source.quantity for source in sources))
    session.add_all([InspectionSource(inspection_no=number, stock_in_operation_id=source.balance.id,
                                      source_ledger_line_id=source.source_ledger_line_id, quantity=source.quantity)
                     for source in sources])
    journal.post(PostingBatch(materials=lines, reservations=reservations))
    return outcome("inspection", inspection.no, task.id, inspection.quantity)


def stamp_targets(session, actor, config):
    _, remaining = stamp_capacity(session, actor, config.task.id, p.STAMP_OUTPUT)
    if remaining <= 0:
        raise DomainError("stamp_input_exceeded", "投料和出料已达计划数量", status_code=409)
    return tuple(target for target in config.inspection_targets if target.inspection_type == "main")


def create_stamp_output(session, journal, actor, config, payload):
    task, stock_id, progress_id = stamp_material(session, actor, payload, p.STAMP_OUTPUT)
    target = next((row for row in config.inspection_targets
                   if row.inspection_type == "main" and row.qc_task_id == payload.qc_task_id), None)
    if target is None or task.id != config.task.id:
        raise DomainError("stamp_target_invalid", "请选择冲压下一道质检工序")
    number = f"I-{journal.no}"
    journal.record("inspection", number)
    _create_inspection(session, journal, actor, task, target, None, number, stock_id, payload.quantity)
    balance = OperationKey(stock_id, task.id, task.department_code, progress_id, None, None,
                           "pending_inspection", "unclassified")
    posted = journal.post(PostingBatch(
        materials=(MaterialLine(balance, payload.quantity),),
        reservations=(ReservationCreate(None, SourceRef(local_line_no=1), payload.quantity, inspection_no=number),),
    ))
    # Direct output originates on this inspection credit, without an earlier input or assignment.
    line = session.get(OperationLedgerLine, posted.material_line_ids[0])
    session.add(InspectionSource(inspection_no=number, stock_in_operation_id=line.stock_in_operation_id,
                                 source_ledger_line_id=line.id, quantity=payload.quantity))
    return outcome("inspection", number, task.id, payload.quantity)


def reinspect_stamp(session, journal, actor, binding, config, payload):
    _, _, task = execution_rows(session, binding)
    require_task_access(session, actor, task, p.STAMP_REINSPECT)
    result = found(session, InspectionResult, binding.result_no)
    if task.operation_node_code != "OP-ST" or not has_inspection_action(
        session, result.inspection_no, "stamp_output", "stamp_reinspect",
    ):
        raise DomainError("stamp_return_invalid", "仅冲压直接出料的返修料可直接复检")
    original = found(session, Inspection, result.inspection_no)
    target = next((row for row in config.inspection_targets
                   if row.inspection_type == "main" and row.qc_task_id == original.qc_task_id), None)
    if target is None:
        raise DomainError("stamp_target_invalid", "原质检工序不可用")
    sources = repair_receipt_sources(session, result)
    if sum(row.quantity for row in sources) != payload.quantity or any(
        row.balance.department_code != task.department_code or row.balance.work_status != "pending_repair"
        for row in sources
    ):
        raise DomainError("stamp_return_changed", "可复检数量已变化，请刷新", status_code=409)
    return _send(session, journal, actor, task, target, sources, None)
