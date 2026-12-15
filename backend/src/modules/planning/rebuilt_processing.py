"""Whole processing submission generated inside send-inspection or direct-result actions."""

from domain import permissions as p
from domain.execution_rules import (
    InspectionTarget,
    expected_inputs,
    next_step,
    passed_progress,
    require_work_hours,
)
from domain.material_posting import PostingBatch
from sqlalchemy import select

from modules.errors import DomainError
from modules.organization.planning_catalog import worker_reference
from modules.planning.persistence_rebuilt_execution import (
    Inspection,
    InspectionResult,
    ProcessingRecord,
)
from modules.planning.rebuilt_assignments import outcome
from modules.planning.rebuilt_execution_facts import (
    execution_quantity,
    execution_rows,
    fact_values,
    found,
    live_sources,
    operation_key,
    require_full_sources,
    stock_rows,
)
from modules.planning.rebuilt_execution_handoffs import (
    HandoffTarget,
    create_direct_handoff,
)
from modules.planning.rebuilt_execution_materials import (
    convert_components,
    move_sources,
)
from modules.planning.rebuilt_operation_access import require_assignment_access
from modules.planning.rebuilt_stock_keys import OperationKey
from modules.planning.rebuilt_stock_progress import ProgressSpec, reuse_stock_progress


def inspection_targets(session, binding, config):
    assignment, repair, _ = execution_rows(session, binding)
    if repair is not None:
        result = found(session, InspectionResult, repair.source_inspection_result_no)
        original = session.scalar(select(Inspection).where(Inspection.processing_record_no == result.processing_record_no))
        if result.quality_assignment_no is None:
            if original is not None:
                raise DomainError("repair_inspection_mode_conflict", "原结果与送检记录的检验方式不一致")
            return ()
        if original is None:
            raise DomainError("repair_inspection_missing", "原QC结果缺少实际送检记录")
        return (InspectionTarget(original.qc_task_id, original.qc_step_no, original.qc_node_code,
                                 original.inspection_workshop_code),)
    following = next_step(config.steps, assignment.step_no)
    if following is not None:
        return tuple(target for target in config.inspection_targets if target.qc_step_no == following.step_no)
    return tuple(target for target in config.inspection_targets if target.qc_step_no is None)


def _held_execution(session, assignment, repair, task, config):
    execution = repair or assignment
    sources = live_sources(session, execution.created_ledger_no, task_id=task.id, worker_code=execution.worker_code)
    components = () if repair else config.assembly_inputs(assignment.step_no)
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
        if any(source.balance.stock_id != assignment.output_stock_id for source in sources):
            raise DomainError("execution_output_material_invalid", "本单持料与目标物料不一致")
    return sources, bool(components)


def prepare_processing(session, journal, actor, binding, config, actual_work_hours, *, for_inspection, result_payload=None):
    assignment, repair, task = execution_rows(session, binding)
    require_assignment_access(session, actor, task, assignment, p.REPAIR_RETURN if repair else p.GRIND_ISSUE)
    if binding.processing_record_no is not None:
        raise DomainError("processing_already_submitted", "本张执行单已整单提交", status_code=409)
    execution = repair or assignment
    worker = worker_reference(session, execution.worker_code, lock=True)
    require_work_hours(worker["pay_type"], actual_work_hours)
    sources, assembly = _held_execution(session, assignment, repair, task, config)
    quantity = execution_quantity(assignment, repair)
    if assembly:
        spec = ProgressSpec(assignment.output_stock_id, task.route_id, process_task_id=task.id)
        specs = [spec]
        if result_payload is not None and result_payload.passed_quantity:
            specs.append(passed_progress(spec, task_id=task.id, node_code=task.node_code,
                                         process_code=assignment.process_code, step_no=assignment.step_no,
                                         steps=config.steps, requires_main_qc=config.main_qc_required))
        progress_id = reuse_stock_progress(session, specs)[spec]
        key = OperationKey(assignment.output_stock_id, task.id, task.department_code, assignment.step_no, progress_id,
                           None if for_inspection else execution.worker_code, None,
                           "pending_inspection" if for_inspection else "processing", "unclassified")
        lines, generated = convert_components(sources, key, quantity)
        processed_sources = (generated,)
        prior_progress_id = progress_id
    else:
        prior_ids = {source.balance.progress_id for source in sources}
        prior_progress_id = next(iter(prior_ids)) if len(prior_ids) == 1 else None
        processed_sources, lines = sources, ()
    number = f"P-{journal.no}"
    record = ProcessingRecord(no=number, **fact_values(journal, actor), assignment_no=assignment.no,
                              repair_no=repair.no if repair else None, prior_progress_id=prior_progress_id,
                              actual_work_hours=actual_work_hours)
    session.add(record)
    session.flush()
    return record, processed_sources, lines


def send_inspection(session, journal, actor, binding, config, payload):
    options = inspection_targets(session, binding, config)
    choices = [target for target in options if payload.qc_task_id is None or target.qc_task_id == payload.qc_task_id]
    if len(choices) != 1:
        raise DomainError("inspection_destination_required", "请选择本次加工实际适用的QC任务")
    destination = choices[0]
    record, sources, initial = prepare_processing(session, journal, actor, binding, config,
                                                  payload.actual_work_hours, for_inspection=True)
    assignment, repair, task = execution_rows(session, binding)
    journal.record("processing_record", record.no)
    if initial:
        lines = initial
        outputs = ((len(initial), sources[0].balance, sources[0].quantity),)
    else:
        keys = [operation_key(source.balance, processing_worker_code=None, work_status="pending_inspection")
                for source in sources]
        lines, outputs = move_sources(sources, keys)
    batch = PostingBatch(materials=lines)
    references = journal.prepare(batch)
    targets = {key: HandoffTarget(destination.qc_task_id, destination.qc_step_no, key.progress_id)
               for _, key, _ in outputs}
    handoff, reservations = create_direct_handoff(
        session, journal, actor, kind="inspection", from_department=task.department_code, to_department="qc",
        outputs=outputs, references=references, targets=targets,
    )
    inspection = Inspection(no=f"I-{journal.no}", **fact_values(journal, actor), processing_record_no=record.no,
                            qc_task_id=destination.qc_task_id, qc_step_no=destination.qc_step_no,
                            qc_node_code=destination.qc_node_code, inspection_workshop_code=destination.workshop_code,
                            handoff_no=handoff.no)
    session.add(inspection)
    journal.post(PostingBatch(materials=lines, reservations=reservations))
    return outcome("inspection", inspection.no, task.id, execution_quantity(assignment, repair))
