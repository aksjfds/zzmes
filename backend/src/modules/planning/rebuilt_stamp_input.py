"""Stamping input is a physical credit against a part's first operation."""

from domain import permissions as p
from domain.material_posting import MaterialLine, PostingBatch
from sqlalchemy import and_, func, select

from modules.engineering.rebuilt_planning_api import part_first_operations
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import Inspection, OperationTask
from modules.planning.persistence_rebuilt_inventory import StockInOperation
from modules.planning.persistence_rebuilt_ledger import OperationLedger, OperationLedgerLine
from modules.planning.rebuilt_operation_access import require_task_access
from modules.planning.rebuilt_stock_keys import OperationKey
from modules.planning.rebuilt_stock_progress import (
    ProgressSpec,
    StockIdentity,
    ensure_stock_identities,
    reuse_stock_progress,
)


def stamp_input_lines():
    return select(
        OperationLedgerLine.ledger_no, StockInOperation.task_id, OperationLedgerLine.quantity_delta,
    ).join_from(
        OperationLedgerLine, StockInOperation, StockInOperation.id == OperationLedgerLine.stock_in_operation_id,
    ).join(OperationLedger, OperationLedger.no == OperationLedgerLine.ledger_no).where(
        OperationLedger.record_kind == "stamp_input", OperationLedgerLine.line_no == 1,
    ).subquery()


def stamp_input_totals(session, task_ids):
    if not task_ids:
        return {}
    origins = part_first_operations()
    eligible = set(session.scalars(select(OperationTask.id).join(origins, and_(
        origins.c.route_id == OperationTask.route_id,
        origins.c.target_node_code == OperationTask.node_code,
        origins.c.part_code == OperationTask.item_code,
    )).where(
        OperationTask.id.in_(task_ids), OperationTask.department_code == "stamp",
        OperationTask.operation_node_code == "OP-ST", OperationTask.item_kind == "part",
    )))
    if not eligible:
        return {}
    # Count original credits even after dispatch, transfer, or consumption.
    lines = stamp_input_lines()
    query = select(lines.c.task_id, func.sum(lines.c.quantity_delta)).where(
        lines.c.task_id.in_(eligible),
    ).group_by(lines.c.task_id)
    totals = dict.fromkeys(eligible, 0)
    totals.update((task_id, int(quantity)) for task_id, quantity in session.execute(query))
    return totals


def stamp_output_totals(session, task_ids):
    if not task_ids:
        return {}
    query = select(Inspection.task_id, func.sum(Inspection.quantity)).join(
        OperationLedger, OperationLedger.no == Inspection.created_ledger_no,
    ).where(
        Inspection.task_id.in_(task_ids), Inspection.reversed_by.is_(None),
        OperationLedger.action_kind == "stamp_output",
    ).group_by(Inspection.task_id)
    return {task_id: int(quantity) for task_id, quantity in session.execute(query)}


def stamp_capacity(session, actor, task_id, permission):
    task = session.get(OperationTask, task_id)
    if task is None:
        raise DomainError("stamp_task_missing", "冲压任务不存在", status_code=404)
    require_task_access(session, actor, task, permission)
    used = stamp_input_totals(session, {task.id}).get(task.id)
    if used is None:
        raise DomainError("stamp_input_invalid", "仅冲压首工序可投料或出料")
    return task, task.task_quantity - used - stamp_output_totals(session, {task.id}).get(task.id, 0)


def stamp_material(session, actor, payload, permission):
    task, remaining = stamp_capacity(session, actor, payload.task_id, permission)
    if payload.quantity > remaining:
        raise DomainError("stamp_input_exceeded", f"投料和出料共用计划数量，剩余 {remaining} 件", status_code=409)
    identity = StockIdentity(task.product_code, task.version, task.edition, task.item_code)
    stock_id = ensure_stock_identities(session, [identity])[identity]
    spec = ProgressSpec(stock_id, task.route_id, process_task_id=task.id)
    progress_id = reuse_stock_progress(session, [spec])[spec]
    return task, stock_id, progress_id


def create_stamp_input(session, journal, actor, payload):
    task, stock_id, progress_id = stamp_material(session, actor, payload, p.STAMP_INPUT)
    balance = OperationKey(
        stock_id, task.id, task.department_code, progress_id, None, None, "idle", "unclassified",
    )
    journal.record("stamp_input", journal.no)
    journal.post(PostingBatch(materials=(MaterialLine(balance, payload.quantity),)))
    return {"record_kind": "stamp_input", "record_no": journal.no, "task_id": task.id, "quantity": payload.quantity}
