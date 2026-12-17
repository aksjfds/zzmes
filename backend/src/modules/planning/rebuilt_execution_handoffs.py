"""Whole direct handoffs between production and QC; no transit material is created."""

from dataclasses import replace

from domain import permissions as p
from domain.material_moves import require_sent
from domain.material_posting import PostingBatch, ReservationCreate, SourceRef
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.rebuilt_receipts import receipt_batch
from modules.planning.persistence_rebuilt_execution import Inspection, InspectionResult
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    StockReservation,
)
from modules.planning.rebuilt_assignments import outcome
from modules.planning.rebuilt_execution_facts import (
    execution_rows,
    fact_values,
    found,
    live_sources,
    operation_key,
    require_full_sources,
)
from modules.planning.rebuilt_execution_materials import move_sources
from modules.planning.rebuilt_operation_access import (
    require_assignment_access,
    require_inspection_access,
    require_task_access,
)


def _reserve_result_transfer(session, journal, actor, number, task, result_no, result_type, outputs, references):
    session.add(MaterialMove(
        no=number, **fact_values(journal, actor),
        move_type="passed_transfer" if result_type == "passed" else "repair_transfer",
        from_department_code="qc", to_department_code=task.department_code,
    ))
    session.flush()
    lines = []
    for index, (credit_no, key, quantity) in enumerate(outputs, 1):
        lines.append(MaterialMoveLine(
            move_no=number, line_no=index, stock_id=key.stock_id, target_stock_id=key.stock_id,
            source_stock_in_operation_id=references[key].id, target_task_id=task.id,
            target_progress_id=key.progress_id, quantity=quantity,
            inspection_result_no=result_no, result_type=result_type,
        ))
    session.add_all(lines)
    session.flush()
    reservations = tuple(ReservationCreate(line.id, SourceRef(local_line_no=credit_no), quantity)
                         for line, (credit_no, _, quantity) in zip(lines, outputs, strict=True))
    return reservations


def create_result_transfer(session, journal, actor, binding, result_type):
    assignment, _, task = execution_rows(session, binding)
    result = found(session, InspectionResult, binding.result_no)
    if not binding.inspection_no:
        raise DomainError("transfer_inspection_required", "生产直接登记的结果不能办理QC交接")
    inspection = found(session, Inspection, binding.inspection_no)
    permission = p.QC_GOOD if result_type == "passed" else p.QC_REPAIR_ORIGINAL
    require_inspection_access(session, actor, inspection, permission)
    if result_type == "passed" and inspection.qc_task_id != task.id:
        raise DomainError("independent_qc_warehouse_required", "主流程质检合格后须按路线入库")
    existing = session.scalar(select(MaterialMoveLine.id).where(
        MaterialMoveLine.inspection_result_no == result.no, MaterialMoveLine.result_type == result_type,
    ).limit(1))
    if existing is not None:
        raise DomainError("result_transfer_duplicate", "本次结果的该类别已发起整单交接", status_code=409)
    quantity = getattr(result, f"{result_type}_quantity")
    if quantity <= 0:
        raise DomainError("result_transfer_empty", "本次结果没有该类物料")
    sources = live_sources(session, result.created_ledger_no, task_id=inspection.qc_task_id,
                           stock_id=result.stock_id, quality_status=result_type)
    require_full_sources(sources, quantity)
    keys = [operation_key(source.balance, work_status="pending_handoff") for source in sources]
    lines, outputs = move_sources(sources, keys)
    number = f"{'PASS' if result_type == 'passed' else 'REPAIR'}-{journal.no}"
    journal.record("material_move", number)
    batch = PostingBatch(materials=lines)
    references = journal.prepare(batch)
    reservations = _reserve_result_transfer(
        session, journal, actor, number, task, result.no, result_type, outputs, references,
    )
    journal.post(replace(batch, reservations=reservations))
    return outcome("material_move", number, task.id, quantity)


def receive_inspection(session, journal, actor, number, payload):
    inspection = found(session, Inspection, number)
    require_inspection_access(session, actor, inspection, p.QC_RECEIVE)
    require_sent(inspection)
    if inspection.received_at is not None:
        raise DomainError("inspection_received", "送检单已确认", status_code=409)
    reservations = tuple(session.scalars(select(StockReservation).where(
        StockReservation.inspection_no == number, StockReservation.released_at.is_(None),
    ).order_by(StockReservation.id)))
    sources = live_sources(session, inspection.created_ledger_no, task_id=inspection.task_id,
                           stock_id=inspection.stock_id)
    require_full_sources(sources, inspection.quantity)
    if {r.source_ledger_line_id: r.quantity for r in reservations} != {
        source.source_ledger_line_id: source.quantity for source in sources
    }:
        raise DomainError("inspection_material_changed", "送检单预占与来源不一致", status_code=409)
    by_source = {source.source_ledger_line_id: source for source in sources}
    ordered = [by_source[r.source_ledger_line_id] for r in reservations]
    targets = [operation_key(source.balance, task_id=inspection.qc_task_id, department_code="qc",
                             processing_worker_code=None, inspection_worker_code=None,
                             work_status="pending_inspection") for source in ordered]
    batch, received, note = receipt_batch(
        payload, range(1, len(ordered) + 1), ordered, targets, [r.id for r in reservations],
    )
    inspection.received_quantity = received
    inspection.received_by = actor.actor_id
    inspection.received_at = journal.operated_at
    inspection.received_ledger_no = journal.no
    journal.record("inspection", number, receipt_note=note)
    journal.post(batch)
    return outcome("inspection", number, inspection.qc_task_id, received)


def receive_result_transfer(session, journal, actor, binding, payload):
    assignment, repair, task = execution_rows(session, binding)
    handoff = found(session, MaterialMove, binding.move_no)
    if handoff.move_type not in {
        "passed_transfer", "repair_transfer",
    }:
        raise DomainError("direct_execution_handoff_required", "此入口只办理生产与QC之间的直接交接")
    require_sent(handoff)
    if handoff.received_at is not None:
        raise DomainError("handoff_already_received", "本交接已全数接收", status_code=409)
    inspection = found(session, Inspection, binding.inspection_no)
    result = found(session, InspectionResult, binding.result_no)
    result_type = "repair" if handoff.move_type == "repair_transfer" else "passed"
    expected_quantity = getattr(result, f"{result_type}_quantity")
    target_task_id = task.id
    lines = tuple(session.scalars(select(MaterialMoveLine).where(
        MaterialMoveLine.move_no == handoff.no,
    ).order_by(MaterialMoveLine.line_no)))
    if handoff.move_type == "passed_transfer" and inspection.inspection_type == "main":
        raise DomainError("independent_qc_warehouse_required", "主流程质检合格后不能回料到生产部门")
    permission = p.REPAIR_RECEIVE if handoff.move_type == "repair_transfer" else p.TRANSFER_CONFIRM
    if assignment:
        require_assignment_access(session, actor, task, assignment, permission)
    else:
        require_task_access(session, actor, task, permission)
    reservations = tuple(session.scalars(select(StockReservation).where(
        StockReservation.move_line_id.in_([line.id for line in lines]), StockReservation.released_at.is_(None),
    ).order_by(StockReservation.id)))
    sources = live_sources(session, handoff.created_ledger_no)
    source_by_id = {source.source_ledger_line_id: source for source in sources}
    by_line = {line.id: line for line in lines}
    selected, targets, quantity = [], [], 0
    reserved_by_line = dict.fromkeys(by_line, 0)
    for reservation in reservations:
        line = by_line[reservation.move_line_id]
        source = source_by_id.get(reservation.source_ledger_line_id)
        if source is None or source.quantity != reservation.quantity or source.balance.id != line.source_stock_in_operation_id:
            raise DomainError("handoff_material_changed", "交接的完整来源或预占已变化", status_code=409)
        selected.append(source)
        reserved_by_line[line.id] += reservation.quantity
        quantity += reservation.quantity
        status = "pending_repair" if handoff.move_type == "repair_transfer" else "idle"
        targets.append(operation_key(source.balance, task_id=line.target_task_id, department_code=handoff.to_department_code,
                                     progress_id=line.target_progress_id,
                                     processing_worker_code=None, inspection_worker_code=None, work_status=status))
    if not lines or any(reserved_by_line[line.id] != line.quantity for line in lines):
        raise DomainError("handoff_incomplete_reservation", "整张交接的有效预占须完整到位", status_code=409)
    if quantity != expected_quantity or any(line.target_task_id != target_task_id for line in lines):
        raise DomainError("handoff_execution_quantity_invalid", "直接交接必须覆盖本次执行或结果类别的全量及实际任务")
    batch, received, note = receipt_batch(
        payload, [by_line[r.move_line_id].line_no for r in reservations], selected, targets,
        [r.id for r in reservations],
    )
    handoff.received_by, handoff.received_at, handoff.received_ledger_no = actor.actor_id, journal.operated_at, journal.no
    journal.record("material_move", handoff.no, receipt_note=note)
    journal.post(batch)
    return outcome("material_move", handoff.no, task.id, received)
