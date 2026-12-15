"""Bounded current-stock and whole-document reads for material actions."""

from collections import defaultdict

from domain import permissions as p
from domain.material_handoffs import FINISHED_WAREHOUSES, handoff_state
from sqlalchemy import and_, or_, select

from modules.engineering.node_api import covered_workshop_codes, permitted_nodes
from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    Inspection,
    InspectionResult,
    OperationTask,
    ProcessingRecord,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialHandoff,
    MaterialHandoffLine,
    MaterialRequest,
    MaterialRequestItem,
    Stock,
    StockInOperation,
    StockInWarehouse,
    WarehouseBin,
)
from modules.planning.rebuilt_consumption import read_source_availability
from modules.planning.rebuilt_material_facts import (
    handoff_source_results,
    require_warehouse_access,
    warehouse_stocks,
)
from modules.planning.rebuilt_operation_access import (
    require_task_access,
)
from modules.planning.rebuilt_stock_keys import BalanceRef
from modules.planning.rebuilt_stock_progress import read_stock_progress

TRANSIT_KINDS = ("requisition", "operation_transfer", "warehouse_in", "scrap_in")


def require_material_reader(actor, *permissions):
    p.require_grant(actor.permissions, *permissions)
    if actor.position == "worker" or actor.actor_role not in {"production", "planner", "business"}:
        raise DomainError("material_reader_denied", "当前账户不能查看物料交接或库存", status_code=403)


def list_bins(session, actor):
    require_material_reader(actor, p.STOCK_VIEW, p.REQUEST_VIEW, p.QC_GOOD, p.QC_SCRAP, p.HANDOFF_CREATE, "sales:view")
    return {"data": [{"code": row.code, "name": row.name, "department_code": row.department_code}
                     for row in session.scalars(select(WarehouseBin).order_by(WarehouseBin.code))]}


def _stock_row(balance, stock, department, progress):
    return {"stock_in_warehouse_id": balance.id, "stock_id": stock.id, "warehouse_code": balance.warehouse_code,
            "department_code": department, "product_code": stock.product_code, "version": stock.version,
            "edition": stock.edition, "item_code": stock.item_code, "progress_id": balance.progress_id,
            "entry_point_code": progress.entry_point_code, "process_task_id": progress.process_task_id,
            "completed_operations": sorted(progress.completed_operations),
            "completed_processes": [{"step_no": step, "process_code": code}
                                    for step, code in sorted(progress.completed_processes, key=lambda value: (value[0] or 0, value[1]))],
            "quality_status": balance.quality_status, "quantity": balance.quantity,
            "reserved_quantity": balance.reserved_quantity,
            "available_quantity": balance.quantity - balance.reserved_quantity}


def list_warehouse_stock(session, actor, *, after_id, limit, warehouse_code=None, task=None, eligible=None, finished=False):
    require_material_reader(actor, p.STOCK_VIEW, p.REQUEST_VIEW, "sales:view", "sales:add")
    query = select(StockInWarehouse, Stock, WarehouseBin.department_code).join(
        Stock, Stock.id == StockInWarehouse.stock_id,
    ).join(WarehouseBin, WarehouseBin.code == StockInWarehouse.warehouse_code).where(
        StockInWarehouse.id > after_id, StockInWarehouse.quantity > 0,
    )
    if task is not None:
        require_task_access(session, actor, task, p.REQUEST_VIEW)
        query = query.where(Stock.product_code == task.product_code, Stock.version == task.version,
                            Stock.edition == task.edition, StockInWarehouse.quality_status == "passed")
    elif actor.actor_role == "production":
        query = query.where(WarehouseBin.department_code == actor.department_code)
    if actor.actor_role == "business" or finished:
        query = query.where(StockInWarehouse.warehouse_code.in_(FINISHED_WAREHOUSES),
                            StockInWarehouse.quality_status == "passed")
    if warehouse_code is not None:
        query = query.where(StockInWarehouse.warehouse_code == warehouse_code)
    rows = list(session.execute(query.order_by(StockInWarehouse.id).limit(limit + 1)))
    page = rows[:limit]
    progress = read_stock_progress(session, [balance.progress_id for balance, _, _ in page])
    data = [_stock_row(balance, stock, department, progress[balance.progress_id]) for balance, stock, department in page
            if task is None or eligible(stock, progress[balance.progress_id], task)]
    return {"data": data, "next_after_id": page[-1][0].id if len(rows) > limit else None}


def warehouse_source_options(session, actor, balance_id, *, after_id, limit, task=None, eligible=None):
    balance, stock = warehouse_stocks(session, [balance_id])[balance_id]
    if task is not None:
        require_task_access(session, actor, task, p.REQUEST_VIEW)
        if balance.quality_status != "passed":
            raise DomainError("request_source_not_passed", "领料只能选择合格物料来源")
        eligible(stock, read_stock_progress(session, [balance.progress_id])[balance.progress_id], task)
    elif actor.actor_role == "business":
        require_material_reader(actor, "sales:view", "sales:add")
        if balance.warehouse_code not in FINISHED_WAREHOUSES or balance.quality_status != "passed":
            raise DomainError("sales_stock_denied", "仅能查看合格成品来源", status_code=403)
    else:
        require_warehouse_access(session, actor, balance.warehouse_code, p.STOCK_VIEW)
    rows = read_source_availability(session, [BalanceRef("warehouse", balance_id)], after_id=after_id, limit=limit)
    return {"data": [{"source_ledger_line_id": row.source_ledger_line_id, "quantity": row.remaining_quantity,
                      "reserved_quantity": row.reserved_quantity,
                      "available_quantity": row.remaining_quantity - row.reserved_quantity} for row in rows],
            "next_after_id": rows[-1].source_ledger_line_id if len(rows) == limit else None}


def _task_scope(session, actor):
    nodes = permitted_nodes(session, actor.scope)
    return and_(OperationTask.department_code == actor.department_code,
                OperationTask.operation_node_code.in_(nodes or ()))


def request_scope(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    source = select(WarehouseBin.code).where(
        WarehouseBin.code == MaterialRequest.warehouse_code, WarehouseBin.department_code == actor.department_code,
    ).exists()
    target = select(OperationTask.id).where(OperationTask.id == MaterialRequest.target_task_id,
                                             _task_scope(session, actor)).exists()
    return or_(source, target)


def _request_rows(session, heads):
    items, tickets = defaultdict(list), {}
    numbers = [row.no for row in heads]
    for item in session.scalars(select(MaterialRequestItem).where(
        MaterialRequestItem.request_no.in_(numbers),
    ).order_by(MaterialRequestItem.line_no)):
        items[item.request_no].append({field: getattr(item, field) for field in (
            "id", "line_no", "stock_in_warehouse_id", "quantity",
        )})
    tickets.update(session.execute(select(MaterialHandoff.request_no, MaterialHandoff.no).where(
        MaterialHandoff.request_no.in_(numbers),
    )).all())
    return [{"no": row.no, "warehouse_code": row.warehouse_code, "target_task_id": row.target_task_id,
             "created_at": row.created_at, "handoff_no": tickets.get(row.no), "items": items[row.no]} for row in heads]


def read_request(session, actor, number):
    require_material_reader(actor, p.REQUEST_VIEW, p.REQUEST_TICKET)
    row = session.scalar(select(MaterialRequest).where(MaterialRequest.no == number, request_scope(session, actor)))
    if row is None:
        raise DomainError("material_request_missing", "领料申请不存在或无权查看", status_code=404)
    return {"data": _request_rows(session, [row])[0]}


def list_requests(session, actor, *, before_no, limit, pending_only=False):
    require_material_reader(actor, p.REQUEST_VIEW, p.REQUEST_TICKET)
    query = select(MaterialRequest).where(request_scope(session, actor))
    if before_no is not None:
        query = query.where(MaterialRequest.no < before_no)
    if pending_only:
        query = query.where(~select(MaterialHandoff.no).where(MaterialHandoff.request_no == MaterialRequest.no).exists())
    rows = list(session.scalars(query.order_by(MaterialRequest.no.desc()).limit(limit + 1)))
    return {"data": _request_rows(session, rows[:limit]),
            "next_before_no": rows[limit - 1].no if len(rows) > limit else None}


def handoff_scope(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    line = MaterialHandoffLine
    target_task = select(OperationTask.id).where(OperationTask.id == line.target_task_id,
                                                _task_scope(session, actor)).exists()
    target_bin = select(WarehouseBin.code).where(
        WarehouseBin.code == line.target_warehouse_code, WarehouseBin.department_code == actor.department_code,
    ).exists()
    source_bin = select(StockInWarehouse.id).join(
        WarehouseBin, WarehouseBin.code == StockInWarehouse.warehouse_code,
    ).where(StockInWarehouse.id == line.source_stock_in_warehouse_id,
            WarehouseBin.department_code == actor.department_code).exists()
    if actor.department_code == "qc":
        source_operation = select(StockInOperation.id).join(
            InspectionResult, InspectionResult.no == line.inspection_result_no,
        ).join(Inspection, Inspection.processing_record_no == InspectionResult.processing_record_no).where(
            StockInOperation.id == line.source_stock_in_operation_id, StockInOperation.department_code == "qc",
            Inspection.inspection_workshop_code.in_(covered_workshop_codes(session, actor.scope)),
        ).exists()
    else:
        source_results = handoff_source_results()
        processes = staff_labels_projection("processes")
        source_operation = select(StockInOperation.id).join(
            OperationTask, OperationTask.id == StockInOperation.task_id,
        ).join(source_results, source_results.c.handoff_line_id == line.id).join(
            InspectionResult, InspectionResult.no == source_results.c.result_no,
        ).join(ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no).join(
            Assignment, Assignment.no == ProcessingRecord.assignment_no,
        ).join(processes, processes.c.code == Assignment.process_code
        ).where(StockInOperation.id == line.source_stock_in_operation_id,
                StockInOperation.department_code == actor.department_code, _task_scope(session, actor),
                Assignment.task_id == OperationTask.id,
                processes.c.workshop_code.in_(covered_workshop_codes(session, actor.scope))).exists()
    sender = and_(MaterialHandoff.from_department_code == actor.department_code, or_(source_operation, source_bin))
    receiver = and_(MaterialHandoff.to_department_code == actor.department_code, or_(target_task, target_bin))
    return select(line.id).where(line.handoff_no == MaterialHandoff.no, or_(sender, receiver)).exists()


def _handoff_rows(session, heads):
    lines = defaultdict(list)
    fields = ("id", "line_no", "stock_id", "target_stock_id", "source_stock_in_operation_id",
              "source_stock_in_warehouse_id", "target_task_id", "target_warehouse_code", "target_progress_id",
              "target_step_no", "quantity", "request_item_id", "inspection_result_no", "result_type")
    for line in session.scalars(select(MaterialHandoffLine).where(
        MaterialHandoffLine.handoff_no.in_([row.no for row in heads]),
    ).order_by(MaterialHandoffLine.line_no)):
        lines[line.handoff_no].append({field: getattr(line, field) for field in fields})
    return [{**{field: getattr(row, field) for field in (
        "no", "handoff_type", "request_no", "from_department_code", "to_department_code",
        "created_at", "confirmed_at", "received_at",
    )}, "state": handoff_state(row), "lines": lines[row.no]} for row in heads]


def read_handoff(session, actor, number):
    require_material_reader(actor, p.HANDOFF_VIEW, p.HISTORY_VIEW)
    row = session.scalar(select(MaterialHandoff).where(
        MaterialHandoff.no == number, MaterialHandoff.handoff_type.in_(TRANSIT_KINDS), handoff_scope(session, actor),
    ))
    if row is None:
        raise DomainError("material_handoff_missing", "在途交接单不存在或无权查看", status_code=404)
    return {"data": _handoff_rows(session, [row])[0]}


def list_handoffs(session, actor, *, before_no, limit, state=None, kind=None):
    require_material_reader(actor, p.HANDOFF_VIEW, p.HISTORY_VIEW)
    query = select(MaterialHandoff).where(MaterialHandoff.handoff_type.in_(TRANSIT_KINDS), handoff_scope(session, actor))
    if before_no is not None:
        query = query.where(MaterialHandoff.no < before_no)
    if kind is not None:
        query = query.where(MaterialHandoff.handoff_type == kind)
    if state == "pending":
        query = query.where(MaterialHandoff.confirmed_at.is_(None), MaterialHandoff.received_at.is_(None))
    elif state == "in_transit":
        query = query.where(MaterialHandoff.confirmed_at.is_not(None), MaterialHandoff.received_at.is_(None))
    elif state == "received":
        query = query.where(MaterialHandoff.received_at.is_not(None))
    rows = list(session.scalars(query.order_by(MaterialHandoff.no.desc()).limit(limit + 1)))
    return {"data": _handoff_rows(session, rows[:limit]),
            "next_before_no": rows[limit - 1].no if len(rows) > limit else None}
