"""Bounded current-stock and whole-document reads for material actions."""

from collections import defaultdict

from domain import permissions as p
from domain.material_moves import FINISHED_WAREHOUSES, handoff_state, warehouse_purpose
from sqlalchemy import and_, func, or_, select

from modules.customer_orders.order_api import order_statuses
from modules.engineering.node_api import covered_workshop_codes, permitted_nodes
from modules.engineering.planning_api import (
    machining_operation_names, material_labels_projection, process_set_members_projection, published_versions,
)
from modules.errors import DomainError
from modules.organization.planning_catalog import shared_worker_scope, staff_labels_projection, staff_scope
from modules.planning.common.read_paging import numbered_query
from modules.planning.execution.persistence import (
    Assignment,
    Inspection,
    InspectionResult,
    OperationTask,
    ProcessingRecord,
    Repair,
)
from modules.planning.materials.persistence import (
    MaterialMove,
    MaterialMoveLine,
    MaterialRequest,
    MaterialRequestItem,
    Stock,
    StockInDocumentItem,
    StockInOperation,
    StockInWarehouse,
    StockProgress,
    StockProgressProcess,
    WarehouseBin,
)
from modules.planning.ledger.persistence import OperationLedger, OperationLedgerLine
from modules.planning.materials.consumption import read_source_availability
from modules.planning.materials.facts import (
    handoff_source_results,
    pending_reclaims,
    remaining_request_quantities,
    require_warehouse_access,
    warehouse_stocks,
)
from modules.planning.operation_access import (
    require_department_operation,
    require_task_access,
)
from modules.planning.plans.queries import task_plan_statement
from modules.planning.materials.stock_keys import BalanceRef
from modules.planning.warehouse.scope import allowed_bin
from modules.planning.materials.stock_progress import read_stock_progress


def require_material_reader(actor, *permissions):
    p.require_grant(actor.permissions, *permissions)
    if actor.actor_role not in {"production", "planner", "business"}:
        raise DomainError("material_reader_denied", "当前账户不能查看物料交接或库存", status_code=403)


def list_bins(session, actor):
    require_material_reader(actor, p.STOCK_VIEW, p.REQUEST_CREATE, p.WAREHOUSE_MANUAL,
                            p.QC_IN, p.QC_SCRAP, p.SCRAP_IN, p.SALES_STOCK)
    bins = select(WarehouseBin).order_by(WarehouseBin.code)
    if actor.department_code == "warehouse":
        bins = bins.where(WarehouseBin.department_code == actor.department_code, allowed_bin(actor, WarehouseBin.code))
    return {"data": [{"code": row.code, "name": row.name, "department_code": row.department_code,
                      "purpose": warehouse_purpose(row.code)}
                     for row in session.scalars(bins)]}


def _stock_row(balance, stock, department, progress, warehouse_name, item_name, product_name):
    return {"warehouse_name": warehouse_name, "product_name": product_name, "item_name": item_name,
            "stock_in_warehouse_id": balance.id, "stock_id": stock.id, "warehouse_code": balance.warehouse_code,
            "department_code": department, "product_code": stock.product_code, "finishing_code": stock.finishing_code,
            "version": stock.version, "item_code": stock.item_code, "progress_id": balance.progress_id,
            "entry_point_code": progress.entry_point_code, "process_task_id": progress.process_task_id,
            "freeze_task_id": progress.freeze_task_id,
            "completed_operations": sorted(progress.completed_operations),
            "completed_processes": [{"process_code": code} for code in sorted(progress.completed_processes)],
            "quality_status": balance.quality_status, "quantity": balance.quantity}


def _attach_stock_names(session, rows, progresses):
    keys = {(spec.route_id, node) for spec in progresses.values() for node in spec.completed_operations}
    operations = machining_operation_names(session, keys)
    process_ids = [key for key, spec in progresses.items() if spec.completed_processes]
    names = defaultdict(list)
    if process_ids:
        recorded = StockProgressProcess
        processes = staff_labels_projection("processes")
        members = process_set_members_projection()
        query = select(recorded.progress_id, processes.c.name).select_from(recorded).join(
            processes, processes.c.code == recorded.process_code,
        ).join(OperationTask, OperationTask.id == recorded.task_id).outerjoin(
            members, and_(members.c.process_set_id == OperationTask.process_set_id,
                                members.c.process_code == recorded.process_code),
        ).where(recorded.progress_id.in_(process_ids)).order_by(recorded.progress_id, members.c.step_no, recorded.id)
        for progress_id, name in session.execute(query):
            names[progress_id].append(name)
    for row in rows:
        spec = progresses[row["progress_id"]]
        row["completed_operation_names"] = [
            operations[spec.route_id, code] for code in row["completed_operations"] if (spec.route_id, code) in operations
        ]
        row["completed_process_names"] = names[row["progress_id"]]


def list_warehouse_stock(session, actor, *, page_number=None, after_id, limit, warehouse_code=None, task=None, policy=None,
                         finished=False, for_order=False, product_code=None):
    if task is not None:
        require_task_access(session, actor, task, p.REQUEST_CREATE)
    elif actor.actor_role == "business":
        require_material_reader(actor, "sales:add" if for_order else p.SALES_STOCK)
    else:
        require_material_reader(actor, p.STOCK_VIEW)
    labels = material_labels_projection()
    query = select(StockInWarehouse, Stock, WarehouseBin.department_code, WarehouseBin.name,
                   labels.c.item_name, labels.c.product_name).join(
        Stock, Stock.id == StockInWarehouse.stock_id,
    ).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.finishing_code == Stock.finishing_code,
        labels.c.item_code == Stock.item_code,
    )).join(WarehouseBin, WarehouseBin.code == StockInWarehouse.warehouse_code).where(
        StockInWarehouse.quantity > 0,
        allowed_bin(actor, StockInWarehouse.warehouse_code),
    )
    if task is not None:
        task_state = task_plan_statement(OperationTask.id).where(OperationTask.id == task.id).subquery()
        reclaim = and_(StockProgress.freeze_task_id == task.id, select(task_state.c.id).where(
            ~task_state.c.frozen, task_state.c.status == "published",
        ).exists())
        query = query.join(StockProgress, StockProgress.id == StockInWarehouse.progress_id).where(
            Stock.product_code == task.product_code, Stock.finishing_code == task.finishing_code,
            Stock.version == task.version, StockInWarehouse.quality_status == "passed",
            reclaim if task.department_code == "stamp" else or_(StockProgress.freeze_task_id.is_(None), reclaim),
        )
    elif actor.actor_role == "production":
        query = query.where(WarehouseBin.department_code == actor.department_code)
    if actor.actor_role == "business" or finished:
        query = query.where(StockInWarehouse.warehouse_code.in_(FINISHED_WAREHOUSES),
                            StockInWarehouse.quality_status == "passed")
    if for_order:
        query = query.where(labels.c.item_kind == "finished",
                            Stock.version.in_(published_versions(Stock.product_code, Stock.finishing_code)))
    if product_code is not None:
        query = query.where(Stock.product_code == product_code)
    if warehouse_code is not None:
        query = query.where(StockInWarehouse.warehouse_code == warehouse_code)
    query, total = numbered_query(
        session, query, (StockInWarehouse.id,), page_number, limit, descending=False, has_cursor=bool(after_id),
    )
    rows = list(session.execute(query.where(StockInWarehouse.id > after_id).order_by(StockInWarehouse.id).limit(limit + 1)))
    page = rows[:limit]
    progress = read_stock_progress(session, [row[0].progress_id for row in page])
    data = [_stock_row(balance, stock, department, progress[balance.progress_id], warehouse_name, item_name, product_name)
            for balance, stock, department, warehouse_name, item_name, product_name in page
            if task is None or policy.eligible(stock, progress[balance.progress_id], task)]
    if task is None and not finished and actor.actor_role != "business" and data:
        _attach_stock_names(session, data, progress)
    if task is not None and data:
        reclaimed = [row for row in data if row["freeze_task_id"] is not None]
        if reclaimed:
            _attach_stock_names(session, reclaimed, {row["progress_id"]: progress[row["progress_id"]] for row in reclaimed})
        pending = pending_reclaims(session, [row["stock_in_warehouse_id"] for row in reclaimed])
        remaining = remaining_request_quantities(session, task, policy) if len(reclaimed) < len(data) else {}
        for row in data:
            row["request_remaining"] = (
                max(0, row["quantity"] - pending.get(row["stock_in_warehouse_id"], 0))
                if row["freeze_task_id"] is not None else remaining.get(row["item_code"], 0)
            )
    return {"data": data, "total": total, "next_after_id": page[-1][0].id if len(rows) > limit else None}


def warehouse_source_options(session, actor, balance_id, *, after_id, limit, task=None, eligible=None, summary_only=False):
    if task is not None:
        require_task_access(session, actor, task, p.REQUEST_CREATE)
    else:
        require_material_reader(actor, p.SALES_STOCK if actor.actor_role == "business" else p.STOCK_VIEW)
    balance, stock = warehouse_stocks(session, [balance_id])[balance_id]
    if task is not None:
        if balance.quality_status != "passed":
            raise DomainError("request_source_not_passed", "领料只能选择合格物料来源")
        eligible(stock, read_stock_progress(session, [balance.progress_id])[balance.progress_id], task)
    elif actor.actor_role == "business":
        if balance.warehouse_code not in FINISHED_WAREHOUSES or balance.quality_status != "passed":
            raise DomainError("sales_stock_denied", "仅能查看合格成品来源", status_code=403)
    else:
        require_warehouse_access(session, actor, balance.warehouse_code, p.STOCK_VIEW)
    if summary_only:
        return {"available_quantity": balance.quantity, "data": [], "next_after_id": None}
    rows = read_source_availability(session, [BalanceRef("warehouse", balance_id)], after_id=after_id, limit=limit)
    line = OperationLedgerLine
    receipts = select(line.id, OperationLedger.operated_at).join_from(
        line, OperationLedger, OperationLedger.no == line.ledger_no,
    ).where(line.id.in_([row.source_ledger_line_id for row in rows]))
    if task is None and actor.actor_role == "production":
        receipts = receipts.outerjoin(MaterialMove, MaterialMove.received_ledger_no == line.ledger_no).add_columns(
            MaterialMove.no.label("inbound_no"), line.quantity_delta.label("inbound_quantity"),
        )
    details = {entry.id: entry for entry in session.execute(receipts).mappings()}
    return {"available_quantity": balance.quantity, "data": [{"source_ledger_line_id": row.source_ledger_line_id, "quantity": row.remaining_quantity,
                      "received_at": details[row.source_ledger_line_id]["operated_at"],
                      "inbound_no": details[row.source_ledger_line_id].get("inbound_no"),
                      "inbound_quantity": details[row.source_ledger_line_id].get("inbound_quantity")} for row in rows],
            "next_after_id": rows[-1].source_ledger_line_id if len(rows) == limit else None}


def _task_scope(session, actor):
    nodes = permitted_nodes(session, actor.scope)
    return and_(OperationTask.department_code == actor.department_code,
                OperationTask.operation_node_code.in_(nodes or ()))


def list_request_tasks(session, actor, *, after_id, limit, keyword):
    require_department_operation(actor, actor.department_code, p.REQUEST_CREATE)
    labels = material_labels_projection()
    task = OperationTask
    candidates = task_plan_statement(
        task.id, task.product_code, task.finishing_code, task.version, task.item_code, task.operation_node_code,
        task.due_date, labels.c.item_name, func.row_number().over(
            partition_by=(task.plan_type, task.plan_id, task.item_code, task.operation_node_code),
            order_by=task.id,
        ).label("occurrence"),
    ).join(labels, and_(
        labels.c.product_code == task.product_code, labels.c.finishing_code == task.finishing_code, labels.c.item_code == task.item_code,
    )).where(_task_scope(session, actor), task.department_code.notin_(("qc", "warehouse", "purchase"))).subquery()
    c = candidates.c
    query = select(c.id, c.plan_no, c.product_code, c.finishing_code, c.version, c.item_code, c.item_name,
                   c.operation_node_code, c.due_date, c.occurrence, c.frozen).where(
        c.status == "published", c.id > after_id,
    )
    if actor.department_code == "stamp":
        query = query.where(~c.frozen, select(StockProgress.id).join(
            StockInWarehouse, StockInWarehouse.progress_id == StockProgress.id,
        ).where(StockProgress.freeze_task_id == c.id, StockInWarehouse.quality_status == "passed",
                StockInWarehouse.quantity > 0).exists())
    if term := keyword.strip():
        query = query.where(or_(*(col.icontains(term, autoescape=True) for col in (
            c.plan_no, c.product_code, c.item_code, c.item_name,
        ))))
    rows = session.execute(query.order_by(c.id).limit(limit + 1)).mappings().all()
    return {"data": [dict(row) for row in rows[:limit]], "next_after_id": rows[limit - 1].id if len(rows) > limit else None}


def request_scope(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    source = select(WarehouseBin.code).where(
        WarehouseBin.code == MaterialRequest.warehouse_code, WarehouseBin.department_code == actor.department_code,
        allowed_bin(actor, WarehouseBin.code),
    ).exists()
    target = select(OperationTask.id).where(OperationTask.id == MaterialRequest.target_task_id,
                                             _task_scope(session, actor)).exists()
    return or_(source, target)


def _cancelable_requests(session, actor, heads, targets):
    required = {p.REQUEST_CREATE, p.LEDGER_VIEW}
    if actor.actor_role != "production" or not required.issubset(actor.permissions):
        return set()
    nodes = permitted_nodes(session, actor.scope)
    candidates = {}
    for row in heads:
        task = targets[row.target_task_id]
        if (task.department_code == actor.department_code and task.status == "published"
                and (nodes is None or task.operation_node_code in nodes)
                and p.may_reverse(actor, row.created_by)):
            candidates[row.no] = task.order_no
    if not candidates:
        return set()
    issued = set(session.scalars(select(MaterialMove.request_no).where(MaterialMove.request_no.in_(list(candidates)))))
    statuses = order_statuses(session, {number for number in candidates.values() if number})
    return {no for no, order in candidates.items() if no not in issued
            and (not order or statuses.get(order) not in {None, "closed"})}


def _request_rows(session, actor, heads):
    items = defaultdict(list)
    numbers = [row.no for row in heads]
    if not numbers:
        return []
    bins = {row.code: row for row in session.scalars(select(WarehouseBin).where(
        WarehouseBin.code.in_({row.warehouse_code for row in heads}),
    ))}
    tasks = task_plan_statement(OperationTask.id, OperationTask.operation_node_code, OperationTask.department_code).where(
        OperationTask.id.in_({row.target_task_id for row in heads}),
    )
    targets = {row.id: row for row in session.execute(tasks)}
    labels = material_labels_projection()
    lines = select(
        MaterialRequestItem, Stock.product_code, labels.c.product_name, Stock.finishing_code, Stock.version,
        Stock.item_code, labels.c.item_name, MaterialMoveLine.quantity,
    ).join_from(
        MaterialRequestItem, StockInWarehouse, StockInWarehouse.id == MaterialRequestItem.stock_in_warehouse_id,
    ).outerjoin(MaterialMoveLine, and_(
        MaterialMoveLine.request_item_id == MaterialRequestItem.id, MaterialMoveLine.reversed_by.is_(None),
    )).join(Stock, Stock.id == StockInWarehouse.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.finishing_code == Stock.finishing_code,
        labels.c.item_code == Stock.item_code,
    )).where(MaterialRequestItem.request_no.in_(numbers)).order_by(MaterialRequestItem.line_no)
    for item, product_code, product_name, finishing_code, version, code, name, issued in session.execute(lines):
        items[item.request_no].append({
            "product_name": product_name, "finishing_code": finishing_code, "version": version,
            "product_code": product_code, "item_code": code, "item_name": name,
            "id": item.id, "line_no": item.line_no, "stock_in_warehouse_id": item.stock_in_warehouse_id,
            "quantity": item.quantity, "issued_quantity": issued,
        })
    moves = select(MaterialMove.request_no, MaterialMove.no, MaterialMove.received_at).where(
        MaterialMove.request_no.in_(numbers),
    )
    tickets = {move.request_no: move for move in session.execute(moves)}
    cancelable = _cancelable_requests(session, actor, heads, targets)
    return [{"no": row.no, "warehouse_code": row.warehouse_code, "target_task_id": row.target_task_id,
             "department_code": targets[row.target_task_id].department_code, "warehouse_name": bins[row.warehouse_code].name,
             "cancel_ledger_no": row.created_ledger_no if row.no in cancelable else None,
             "can_issue": (row.no not in tickets and p.REQUEST_TICKET in actor.permissions
                           and bins[row.warehouse_code].department_code == actor.department_code),
             "plan_no": targets[row.target_task_id].plan_no, "frozen": targets[row.target_task_id].frozen,
             "operation_node_code": targets[row.target_task_id].operation_node_code,
             "created_at": row.created_at, "items": items[row.no],
             "move_no": tickets[row.no].no if row.no in tickets else None,
             "move_state": handoff_state(tickets[row.no]) if row.no in tickets else None} for row in heads]


def read_request(session, actor, number):
    require_material_reader(actor, p.REQUEST_VIEW)
    row = session.scalar(select(MaterialRequest).where(MaterialRequest.no == number, request_scope(session, actor)))
    if row is None:
        raise DomainError("material_request_missing", "领料申请不存在或无权查看", status_code=404)
    return {"data": _request_rows(session, actor, [row])[0]}


def list_requests(session, actor, *, page_number=None, before_no, limit, pending_only=False):
    if pending_only:
        require_material_reader(actor, p.REQUEST_VIEW, p.REQUEST_TICKET)
    else:
        require_material_reader(actor, p.REQUEST_VIEW)
    ticket_only = p.REQUEST_VIEW not in actor.permissions
    if ticket_only or (actor.actor_role == "production" and actor.department_code == "warehouse"):
        query = select(MaterialRequest).join(
            WarehouseBin, WarehouseBin.code == MaterialRequest.warehouse_code,
        ).join(OperationTask, OperationTask.id == MaterialRequest.target_task_id).where(
            WarehouseBin.department_code == actor.department_code,
        )
        if actor.department_code == "warehouse":
            query = query.where(OperationTask.department_code != actor.department_code,
                                allowed_bin(actor, MaterialRequest.warehouse_code))
    else:
        query = select(MaterialRequest).where(request_scope(session, actor))
    if pending_only:
        query = query.where(~select(MaterialMove.no).where(MaterialMove.request_no == MaterialRequest.no).exists())
    query, total = numbered_query(session, query, (MaterialRequest.no,), page_number, limit, has_cursor=before_no is not None)
    if before_no is not None:
        query = query.where(MaterialRequest.no < before_no)
    rows = list(session.scalars(query.order_by(MaterialRequest.no.desc()).limit(limit + 1)))
    return {"data": _request_rows(session, actor, rows[:limit]),
            "total": total, "next_before_no": rows[limit - 1].no if len(rows) > limit else None}


def repair_scrap_sender(session, actor):
    shops = covered_workshop_codes(session, actor.scope)
    processes = staff_labels_projection("processes")
    return select(StockInDocumentItem.id).select_from(StockInDocumentItem).join(
        OperationLedgerLine, OperationLedgerLine.id == StockInDocumentItem.source_ledger_line_id,
    ).join(Repair, Repair.created_ledger_no == OperationLedgerLine.ledger_no).join(
        OperationTask, OperationTask.id == Repair.task_id,
    ).join(processes, processes.c.code == Repair.process_code).where(
        StockInDocumentItem.move_line_id == MaterialMoveLine.id,
        OperationTask.department_code == "assembly", _task_scope(session, actor),
        shared_worker_scope(actor.department_code, shops, Repair.process_code, Repair.worker_code),
        staff_scope(processes.c, actor.department_code, shops),
    ).correlate(MaterialMoveLine).exists()


def handoff_scope(session, actor, *, side=None):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    line = MaterialMoveLine
    if actor.department_code == "warehouse":
        # Require access to every line before returning the complete document.
        source = select(StockInWarehouse.id).join(
            WarehouseBin, WarehouseBin.code == StockInWarehouse.warehouse_code,
        ).where(StockInWarehouse.id == line.source_stock_in_warehouse_id,
                WarehouseBin.department_code == "warehouse", allowed_bin(actor, WarehouseBin.code)).correlate(line).exists()
        target = select(WarehouseBin.code).where(
            WarehouseBin.code == line.target_warehouse_code, WarehouseBin.department_code == "warehouse",
            allowed_bin(actor, WarehouseBin.code),
        ).correlate(line).exists()
        lines = select(line.id).where(line.move_no == MaterialMove.no).correlate(MaterialMove)
        sender = and_(MaterialMove.from_department_code == "warehouse", ~lines.where(~source).exists())
        receiver = and_(MaterialMove.sent_at.is_not(None), MaterialMove.to_department_code == "warehouse",
                        ~lines.where(~target).exists())
        return and_(lines.exists(), {"sender": sender, "receiver": receiver, None: or_(sender, receiver)}[side])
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
        ).join(Inspection, Inspection.no == InspectionResult.inspection_no).where(
            StockInOperation.id == line.source_stock_in_operation_id, StockInOperation.department_code == "qc",
            Inspection.inspection_workshop_code.in_(covered_workshop_codes(session, actor.scope)),
        ).exists()
    else:
        source_results = handoff_source_results()
        shops = covered_workshop_codes(session, actor.scope)
        processes = staff_labels_projection("processes")
        source_operation = select(StockInOperation.id).join(
            OperationTask, OperationTask.id == StockInOperation.task_id,
        ).join(source_results, source_results.c.move_line_id == line.id).join(
            InspectionResult, InspectionResult.no == source_results.c.result_no,
        ).outerjoin(Inspection, Inspection.no == InspectionResult.inspection_no).outerjoin(
            ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no,
        ).outerjoin(Assignment, Assignment.no == ProcessingRecord.assignment_no).outerjoin(
            processes, processes.c.code == Assignment.process_code,
        ).where(StockInOperation.id == line.source_stock_in_operation_id,
                StockInOperation.department_code == actor.department_code, _task_scope(session, actor),
                or_(and_(Inspection.inspection_type == "freeze", Inspection.task_id == OperationTask.id),
                    and_(Assignment.task_id == OperationTask.id,
                         shared_worker_scope(actor.department_code, shops, Assignment.process_code, Assignment.worker_code),
                         staff_scope(processes.c, actor.department_code, shops)))).exists()
    if actor.department_code == "assembly":
        source_operation = or_(source_operation, and_(MaterialMove.move_type == "scrap_in",
                                                      repair_scrap_sender(session, actor)))
    sender = and_(MaterialMove.from_department_code == actor.department_code, or_(source_operation, source_bin))
    receiver = and_(MaterialMove.sent_at.is_not(None), MaterialMove.to_department_code == actor.department_code,
                    or_(target_task, target_bin))
    return select(line.id).where(
        line.move_no == MaterialMove.no, {"sender": sender, "receiver": receiver, None: or_(sender, receiver)}[side],
    ).correlate(MaterialMove).exists()
