"""Whole direct handoffs between production and QC."""

from collections import Counter

from domain import permissions as p
from domain.material_moves import require_sent
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.rebuilt_document_stock import document_shares, output_to_document
from modules.planning.rebuilt_receipts import receipt_batch
from modules.planning.persistence_rebuilt_execution import Inspection, InspectionResult
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
)
from modules.planning.rebuilt_assignments import outcome
from modules.planning.rebuilt_execution_facts import (
    execution_rows,
    sent_fact_values,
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


def _create_transfer_lines(session, journal, actor, number, task, result_no, outputs, references):
    session.add(MaterialMove(
        no=number, **sent_fact_values(journal, actor),
        move_type="return_transfer",
        from_department_code="qc", to_department_code=task.department_code,
    ))
    session.flush()
    lines = []
    for index, (credit_no, key, quantity) in enumerate(outputs, 1):
        lines.append(MaterialMoveLine(
            move_no=number, line_no=index, stock_id=key.stock_id, target_stock_id=key.stock_id,
            source_stock_in_operation_id=references[key].id, target_task_id=task.id,
            target_progress_id=key.progress_id, quantity=quantity,
            inspection_result_no=result_no, result_type=key.quality_status,
        ))
    session.add_all(lines)
    session.flush()
    return lines


def create_result_transfer(session, journal, actor, binding):
    _, _, task = execution_rows(session, binding)
    if not binding.inspection_no:
        raise DomainError("transfer_inspection_required", "只有质检结果可以回料")
    inspection = found(session, Inspection, binding.inspection_no)
    require_inspection_access(session, actor, inspection, p.RETURN_CREATE)
    result = found(session, InspectionResult, binding.result_no)
    # A historical ticket may already cover just one category.
    claimed = set(session.scalars(select(MaterialMoveLine.result_type).where(
        MaterialMoveLine.inspection_result_no == result.no,
    )))
    sources = []
    for kind in ("passed", "repair"):
        if kind == "passed" and inspection.inspection_type != "process":
            continue
        quantity = getattr(result, f"{kind}_quantity")
        if not quantity or kind in claimed:
            continue
        shares = live_sources(session, result.created_ledger_no, task_id=inspection.qc_task_id,
                              stock_id=result.stock_id, quality_status=kind)
        require_full_sources(shares, quantity)
        sources.extend(shares)
    if not sources:
        raise DomainError("result_transfer_duplicate", "没有待回料的物料，请刷新送检单", status_code=409)
    keys = [operation_key(source.balance, work_status="pending_handoff") for source in sources]
    lines, outputs = move_sources(sources, keys)
    number = f"RETURN-{journal.no}"
    journal.record("material_move", number)

    def create_lines(references):
        return _create_transfer_lines(session, journal, actor, number, task, result.no, outputs, references)

    output_to_document(session, journal, lines, outputs, create_lines=create_lines)
    return outcome("material_move", number, task.id, sum(source.quantity for source in sources))


def receive_inspection(session, journal, actor, number, payload):
    inspection = found(session, Inspection, number)
    require_inspection_access(session, actor, inspection, p.QC_RECEIVE)
    require_sent(inspection)
    if inspection.received_at is not None:
        raise DomainError("inspection_received", "送检单已确认", status_code=409)
    ordered = document_shares(session, inspection)
    targets = [operation_key(source.balance, task_id=inspection.qc_task_id, department_code="qc",
                             processing_worker_code=None, inspection_worker_code=None,
                             work_status="pending_inspection") for source in ordered]
    batch, received, note = receipt_batch(
        payload, range(1, len(ordered) + 1), ordered, targets, [s.item_id for s in ordered],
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
    if handoff.move_type != "return_transfer":
        raise DomainError("direct_execution_handoff_required", "请选择回料单")
    require_sent(handoff)
    if handoff.received_at is not None:
        raise DomainError("handoff_already_received", "回料单已接收", status_code=409)
    inspection = found(session, Inspection, binding.inspection_no)
    result = found(session, InspectionResult, binding.result_no)
    if assignment:
        require_assignment_access(session, actor, task, assignment, p.RETURN_RECEIVE)
    else:
        require_task_access(session, actor, task, p.RETURN_RECEIVE)
    selected = document_shares(session, handoff)
    totals = Counter()
    targets = []
    for source in selected:
        line = source.line
        kind = line.result_type
        if (kind not in {"passed", "repair"} or kind != source.balance.quality_status
                or line.target_task_id != task.id or line.inspection_result_no != result.no
                or (kind == "passed" and inspection.inspection_type != "process")):
            raise DomainError("return_line_invalid", "回料明细与质检结果不符")
        totals[kind] += source.quantity
        status = "pending_repair" if kind == "repair" else "idle"
        targets.append(operation_key(source.balance, task_id=task.id, department_code=handoff.to_department_code,
                                     progress_id=line.target_progress_id,
                                     processing_worker_code=None, inspection_worker_code=None, work_status=status))
    if not totals or any(count != getattr(result, f"{kind}_quantity") for kind, count in totals.items()):
        raise DomainError("handoff_execution_quantity_invalid", "回料数量与质检结果不符")
    batch, received, note = receipt_batch(
        payload, [s.line.line_no for s in selected], selected, targets,
        [s.item_id for s in selected],
    )
    handoff.received_by, handoff.received_at, handoff.received_ledger_no = actor.actor_id, journal.operated_at, journal.no
    journal.record("material_move", handoff.no, receipt_note=note)
    journal.post(batch)
    return outcome("material_move", handoff.no, task.id, received)
