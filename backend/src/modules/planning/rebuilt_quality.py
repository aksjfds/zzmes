"""Whole QC assignment and four-way results with immutable per-source progress."""

from domain import permissions as p
from domain.execution_rules import (
    allocate_results,
    passed_progress,
    result_quantities,
)
from domain.material_posting import PostingBatch

from modules.engineering.node_api import require_inspection_worker
from modules.errors import DomainError
from modules.organization.planning_catalog import worker_reference
from modules.planning.persistence_rebuilt_execution import (
    Inspection,
    InspectionResult,
    InspectionResultOutput,
    OperationTask,
    ProcessingRecord,
    QualityAssignment,
)
from modules.planning.rebuilt_assignments import outcome
from modules.planning.rebuilt_execution_facts import (
    quality_result_permission,
    execution_quantity,
    execution_rows,
    fact_values,
    found,
    live_sources,
    operation_key,
    require_full_sources,
)
from modules.planning.rebuilt_execution_materials import move_sources, result_movements
from modules.planning.rebuilt_operation_access import (
    require_inspection_access,
    require_quality_result_access,
)
from modules.planning.rebuilt_processing import inspection_targets, submission_sources
from modules.planning.rebuilt_stock_progress import (
    read_stock_progress,
    reuse_stock_progress,
)


def assign_inspection(session, journal, actor, binding, payload):
    inspection = found(session, Inspection, binding.inspection_no)
    require_inspection_access(session, actor, inspection, p.QC_ASSIGN)
    if binding.quality_assignment_no is not None or binding.result_no is not None:
        raise DomainError("quality_assignment_exists", "该送检单已派检", status_code=409)
    if inspection.received_at is None:
        raise DomainError("inspection_receipt_required", "品质部必须先确认接收")
    worker = worker_reference(session, payload.inspector_worker_code, lock=True)
    require_inspection_worker(session, worker)
    if worker["workshop_code"] != inspection.inspection_workshop_code:
        raise DomainError("inspection_worker_workshop_invalid", "请选择本次检验车间的计件质检工人")
    quantity = inspection.received_quantity
    sources = live_sources(session, inspection.received_ledger_no, task_id=inspection.qc_task_id,
                           stock_id=inspection.stock_id)
    require_full_sources(sources, quantity)
    if any(source.balance.department_code != "qc" or source.balance.work_status != "pending_inspection"
           or source.balance.inspection_worker_code is not None for source in sources):
        raise DomainError("inspection_material_not_ready", "送检物料尚未完整处于待检状态")
    number = f"Q-{journal.no}"
    session.add(QualityAssignment(no=number, **fact_values(journal, actor), inspection_no=inspection.no,
                                  inspector_worker_code=payload.inspector_worker_code))
    journal.record("quality_assignment", number)
    targets = [operation_key(source.balance, inspection_worker_code=payload.inspector_worker_code,
                             work_status="inspecting") for source in sources]
    lines, _ = move_sources(sources, targets)
    journal.post(PostingBatch(materials=lines))
    return outcome("quality_assignment", number, inspection.qc_task_id, quantity)


_RESULT_STATUS = {"passed": "idle", "repair": "pending_repair", "scrap": "pending_scrap"}


def _quality_position(balance, kind, progress_id):
    return operation_key(balance, progress_id=progress_id, processing_worker_code=None,
                         inspection_worker_code=None, quality_status=kind, work_status=_RESULT_STATUS[kind])


def _result_targets(session, sources, allocations, assignment, task, config, inspection):
    # 转仓检验只判定实物，不完成原工序、加工工艺或路线 QC。返修复检同样保留原进度。
    if inspection is not None and inspection.inspection_type == "freeze":
        return {
            (source.source_ledger_line_id, kind): _quality_position(source.balance, kind, source.balance.progress_id)
            for source in sources for kind in _RESULT_STATUS
            if allocations[source.source_ledger_line_id][kind]
        }
    specs = read_stock_progress(session, {source.balance.progress_id for source in sources})
    independent = inspection is not None and inspection.qc_task_id != task.id
    qc_task = found(session, OperationTask, inspection.qc_task_id) if independent else None
    # 直送主流程的最后一道工艺与 QC 同时合格。返修复检也归原路线末工艺。
    process_code = assignment.process_code if not independent else (
        config.members[-1] if config.members and inspection.processing_record_no else None
    )
    target_specs, positions = {}, {}
    by_source = {source.source_ledger_line_id: source for source in sources}
    for source in sources:
        original = specs[source.balance.progress_id]
        if original.completed_processes and original.process_task_id != task.id:
            raise DomainError("inspection_progress_scope_invalid", "该份物料的加工进度不属于原生产任务")
        for kind in _RESULT_STATUS:
            if not allocations[source.source_ledger_line_id][kind]:
                continue
            spec = passed_progress(
                original, task_id=task.id, node_code=task.node_code, process_code=process_code,
                members=config.members, independent_qc=independent,
                qc_node_code=qc_task.node_code if qc_task else None, requires_main_qc=config.main_qc_required,
            ) if kind == "passed" else original
            target_specs[source.source_ledger_line_id, kind] = spec
    ids = reuse_stock_progress(session, target_specs.values())
    for (source_id, kind), spec in target_specs.items():
        source = by_source[source_id]
        positions[source_id, kind] = _quality_position(source.balance, kind, ids[spec])
    return positions


def _write_result(session, journal, actor, binding, config, payload, record, sources, inspection, quality):
    assignment, repair, task = execution_rows(session, binding)
    quantity = inspection.received_quantity if inspection else execution_quantity(assignment, repair)
    counts = result_quantities(payload, quantity)
    allocations = allocate_results({source.source_ledger_line_id: source.quantity for source in sources},
                                   counts)
    targets = _result_targets(session, sources, allocations, assignment, task, config, inspection)
    lines, outputs = result_movements(sources, allocations, targets)
    number = f"Z-{journal.no}"
    result = InspectionResult(no=number, **fact_values(journal, actor), processing_record_no=record.no if record else None,
                              task_id=task.id, stock_id=inspection.stock_id if inspection else assignment.output_stock_id,
                              inspection_no=inspection.no if inspection else None,
                              quality_assignment_no=quality.no if quality else None,
                              **{f"{kind}_quantity": value for kind, value in counts.items()})
    session.add(result)
    journal.record("inspection_result", number)
    posted = journal.post(PostingBatch(materials=lines))
    session.add_all([InspectionResultOutput(inspection_result_no=number, result_type=kind,
                                            ledger_line_id=posted.material_line_ids[line_no - 1])
                     for line_no, kind in outputs])
    session.flush()
    return outcome("inspection_result", number, inspection.qc_task_id if inspection else task.id, quantity)


def record_direct_result(session, journal, actor, binding, config, payload):
    if binding.repair_no:
        targets = inspection_targets(session, binding, config)
        if not binding.assignment_no or any(target.inspection_type != "process" for target in targets):
            raise DomainError("inspection_required", "返修料须送回原质检工序复检")
    assignment, _, _ = execution_rows(session, binding)
    if not config.can_record(assignment.process_code):
        raise DomainError("inspection_required", "此工艺须按路线送检，不能自检录入")
    permission = p.REPAIR_RESULT if binding.repair_no else p.GRIND_RESULT
    record, sources = submission_sources(session, actor, binding, config, payload, permission)
    return _write_result(session, journal, actor, binding, config, payload, record, sources, None, None)


def record_quality_result(session, journal, actor, binding, config, payload):
    if binding.result_no is not None:
        raise DomainError("inspection_result_exists", "本单已录入结果", status_code=409)
    permission = quality_result_permission(session, binding)
    if actor.position not in {"supervisor", "clerk"}:
        raise DomainError("inspection_actor_denied", "须由品质部主管或授权文员录入结果", status_code=403)
    quality, inspection = require_quality_result_access(session, actor, binding.quality_assignment_no, permission)
    record = found(session, ProcessingRecord, inspection.processing_record_no) if inspection.processing_record_no else None
    sources = live_sources(session, quality.created_ledger_no, task_id=inspection.qc_task_id,
                           stock_id=inspection.stock_id, inspector_code=quality.inspector_worker_code)
    require_full_sources(sources, inspection.received_quantity)
    if any(source.balance.work_status != "inspecting" for source in sources):
        raise DomainError("inspection_material_changed", "本张派检单的物料状态已变化", status_code=409)
    return _write_result(session, journal, actor, binding, config, payload, record, sources, inspection, quality)
