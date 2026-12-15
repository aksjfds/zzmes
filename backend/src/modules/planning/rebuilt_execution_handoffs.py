"""Whole direct handoffs between production and QC; no transit material is created."""

from dataclasses import dataclass, replace

from domain import permissions as p
from domain.execution_rules import next_step
from domain.material_posting import PostingBatch, ReservationCreate, SourceRef
from sqlalchemy import select

from modules.errors import DomainError
from modules.organization.planning_catalog import process_locations
from modules.planning.persistence_rebuilt_execution import Inspection, InspectionResult
from modules.planning.persistence_rebuilt_inventory import (
    MaterialHandoff,
    MaterialHandoffLine,
    StockReservation,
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
)
from modules.planning.rebuilt_execution_materials import move_sources
from modules.planning.rebuilt_operation_access import (
    require_inspection_access,
    require_task_access,
)


@dataclass(frozen=True, slots=True)
class HandoffTarget:
    task_id: int
    step_no: int | None
    progress_id: int


def create_direct_handoff(session, journal, actor, *, kind, from_department, to_department, outputs,
                          references, targets, result_no=None, result_type=None):
    handoff = MaterialHandoff(no=f"H-{journal.no}", **fact_values(journal, actor), handoff_type=kind,
                              transfer_mode="direct", from_department_code=from_department,
                              to_department_code=to_department)
    session.add(handoff)
    session.flush()
    lines = []
    for index, (credit_no, key, quantity) in enumerate(outputs, 1):
        target = targets[key]
        lines.append(MaterialHandoffLine(
            handoff_no=handoff.no, line_no=index, stock_id=key.stock_id, target_stock_id=key.stock_id,
            source_stock_in_operation_id=references[key].id, target_task_id=target.task_id,
            target_step_no=target.step_no, target_progress_id=target.progress_id, quantity=quantity,
            inspection_result_no=result_no, result_type=result_type,
        ))
    session.add_all(lines)
    session.flush()
    reservations = tuple(ReservationCreate(line.id, SourceRef(local_line_no=credit_no), quantity)
                         for line, (credit_no, _, quantity) in zip(lines, outputs, strict=True))
    return handoff, reservations


def create_result_transfer(session, journal, actor, binding, result_type):
    assignment, _, task = execution_rows(session, binding)
    result = found(session, InspectionResult, binding.result_no)
    inspection = found(session, Inspection, binding.inspection_no)
    permission = p.QC_GOOD if result_type == "passed" else p.QC_REPAIR_ORIGINAL
    require_inspection_access(session, actor, inspection, permission)
    if result_type == "passed" and inspection.qc_task_id != task.id:
        raise DomainError("independent_qc_warehouse_required", "独立QC合格料须按主路线办理后续入库交接")
    existing = session.scalar(select(MaterialHandoffLine.id).where(
        MaterialHandoffLine.inspection_result_no == result.no, MaterialHandoffLine.result_type == result_type,
    ).limit(1))
    if existing is not None:
        raise DomainError("result_transfer_duplicate", "本次结果的该类别已发起整单交接", status_code=409)
    quantity = getattr(result, f"{result_type}_quantity")
    if quantity <= 0:
        raise DomainError("result_transfer_empty", "本次结果没有该类物料")
    sources = live_sources(session, result.created_ledger_no, task_id=inspection.qc_task_id,
                           stock_id=assignment.output_stock_id, quality_status=result_type)
    require_full_sources(sources, quantity)
    keys = [operation_key(source.balance, work_status="pending_handoff") for source in sources]
    lines, outputs = move_sources(sources, keys)
    number = f"H-{journal.no}"
    journal.record("material_handoff", number)
    batch = PostingBatch(materials=lines)
    references = journal.prepare(batch)
    targets = {key: HandoffTarget(task.id, assignment.step_no if result_type == "repair" else key.current_step_no,
                                  key.progress_id) for key in keys}
    handoff, reservations = create_direct_handoff(
        session, journal, actor, kind="passed_transfer" if result_type == "passed" else "repair_transfer",
        from_department="qc", to_department=task.department_code, outputs=outputs, references=references,
        targets=targets, result_no=result.no, result_type=result_type,
    )
    journal.post(replace(batch, reservations=reservations))
    return outcome("material_handoff", handoff.no, task.id, quantity)


def receive_direct_handoff(session, journal, actor, binding, config):
    assignment, repair, task = execution_rows(session, binding)
    handoff = found(session, MaterialHandoff, binding.handoff_no)
    if handoff.transfer_mode != "direct" or handoff.handoff_type not in {
        "inspection", "passed_transfer", "repair_transfer",
    }:
        raise DomainError("direct_execution_handoff_required", "此入口只办理生产与QC之间的直接交接")
    if handoff.received_at is not None:
        raise DomainError("handoff_already_received", "本交接已全数接收", status_code=409)
    inspection = found(session, Inspection, binding.inspection_no)
    if handoff.handoff_type == "inspection":
        require_inspection_access(session, actor, inspection, p.QC_RECEIVE)
        expected_quantity = execution_quantity(assignment, repair)
        target_task_id = inspection.qc_task_id
    else:
        result = found(session, InspectionResult, binding.result_no)
        result_type = "repair" if handoff.handoff_type == "repair_transfer" else "passed"
        expected_quantity = getattr(result, f"{result_type}_quantity")
        target_task_id = task.id
    lines = tuple(session.scalars(select(MaterialHandoffLine).where(
        MaterialHandoffLine.handoff_no == handoff.no,
    ).order_by(MaterialHandoffLine.line_no)))
    if handoff.handoff_type != "inspection":
        expected_step = assignment.step_no
        if handoff.handoff_type == "passed_transfer":
            if inspection.qc_task_id != task.id:
                raise DomainError("independent_qc_warehouse_required", "独立QC合格料不能经此入口退回生产")
            following = next_step(config.steps, inspection.qc_step_no)
            expected_step = following.step_no if following else assignment.step_no
        _require_return_access(session, actor, task, assignment, config, handoff, lines, expected_step)
    reservations = tuple(session.scalars(select(StockReservation).where(
        StockReservation.handoff_line_id.in_([line.id for line in lines]), StockReservation.released_at.is_(None),
    ).order_by(StockReservation.id)))
    sources = live_sources(session, handoff.created_ledger_no)
    source_by_id = {source.source_ledger_line_id: source for source in sources}
    by_line = {line.id: line for line in lines}
    selected, targets, quantity = [], [], 0
    reserved_by_line = dict.fromkeys(by_line, 0)
    for reservation in reservations:
        line = by_line[reservation.handoff_line_id]
        source = source_by_id.get(reservation.source_ledger_line_id)
        if source is None or source.quantity != reservation.quantity or source.balance.id != line.source_stock_in_operation_id:
            raise DomainError("handoff_material_changed", "交接的完整来源或预占已变化", status_code=409)
        selected.append(source)
        reserved_by_line[line.id] += reservation.quantity
        quantity += reservation.quantity
        status = "pending_inspection" if handoff.handoff_type == "inspection" else (
            "pending_repair" if handoff.handoff_type == "repair_transfer" else "idle"
        )
        targets.append(operation_key(source.balance, task_id=line.target_task_id, department_code=handoff.to_department_code,
                                     current_step_no=line.target_step_no, progress_id=line.target_progress_id,
                                     processing_worker_code=None, inspection_worker_code=None, work_status=status))
    if not lines or any(reserved_by_line[line.id] != line.quantity for line in lines):
        raise DomainError("handoff_incomplete_reservation", "整张交接的有效预占须完整到位", status_code=409)
    if quantity != expected_quantity or any(line.target_task_id != target_task_id for line in lines):
        raise DomainError("handoff_execution_quantity_invalid", "直接交接必须覆盖本次执行或结果类别的全量及实际任务")
    handoff.received_by, handoff.received_at, handoff.received_ledger_no = actor.actor_id, journal.operated_at, journal.no
    journal.record("material_handoff", handoff.no)
    movements, _ = move_sources(selected, targets)
    journal.post(PostingBatch(materials=movements, release_reservation_ids=tuple(row.id for row in reservations)))
    return outcome("material_handoff", handoff.no, inspection.qc_task_id if handoff.handoff_type == "inspection" else task.id,
                   quantity)


def _require_return_access(session, actor, task, assignment, config, handoff, lines, expected_step):
    steps = {step.step_no: step for step in config.steps}
    codes = set()
    for line in lines:
        if line.target_step_no != expected_step:
            raise DomainError("qc_return_step_invalid", "QC回料步骤与本次合格或返修去向不一致")
        step = steps.get(line.target_step_no)
        if line.target_step_no is not None and (step is None or step.department_code != task.department_code):
            raise DomainError("qc_return_step_invalid", "QC回料必须接收至实际生产工艺")
        codes.add(step.process_code if step else assignment.process_code)
    places = process_locations(session, codes, active_only=False)
    if places.keys() != codes or not lines:
        raise DomainError("qc_return_process_missing", "接收工艺归属不完整")
    permission = p.REPAIR_RECEIVE if handoff.handoff_type == "repair_transfer" else p.TRANSFER_CONFIRM
    for place in places.values():
        require_task_access(session, actor, task, permission, workshop_code=place.workshop_code)
