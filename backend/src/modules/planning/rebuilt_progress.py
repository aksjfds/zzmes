"""Paged actual plan progress and current stock; no clerk-position reconstruction."""

from collections import defaultdict

from domain import permissions as p
from sqlalchemy import and_, func, literal, or_, select

from modules.customer_orders.rebuilt_order_api import order_dates_projection, order_quantities_projection
from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.rebuilt_document_feed import document_headers, document_lines, returned_quantity
from modules.planning.rebuilt_read_paging import numbered_query, read_list_page
from modules.planning.persistence_rebuilt_execution import InspectionResult, OperationTask
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    Stock,
    StockSourceBalance,
    StockInOperation,
    StockInWarehouse,
    WarehouseBin,
)
from modules.planning.persistence_rebuilt_plans import (
    ProductionPlan,
    ProductionPlanItem,
)
from modules.planning.rebuilt_plan_commands import PLAN_MODELS
from modules.planning.rebuilt_plan_queries import (
    _serialize_plans,
    completion_statement,
    task_plan_statement,
    task_snapshot,
)
from modules.planning.rebuilt_progress_facts import (
    task_flow_quantities,
    task_metrics,
    warehouse_receipts,
)
from modules.planning.rebuilt_record_scope import (
    document_scope,
    operation_stock_visibility,
    result_visibility,
)
from modules.planning.rebuilt_stock_progress import read_stock_progress


def progress_tasks(session, kind, item_ids):
    labels = material_labels_projection()
    rows = list(session.execute(select(OperationTask, labels.c.item_name).join(labels, and_(
        labels.c.product_code == OperationTask.product_code, labels.c.version == OperationTask.version,
        labels.c.item_code == OperationTask.item_code,
    )).where(OperationTask.plan_type == kind, OperationTask.plan_id.in_(item_ids)).order_by(OperationTask.id)))
    ids = {row.id for row, _ in rows}
    metrics, flows = task_metrics(session, ids), task_flow_quantities(session, ids)
    grouped = defaultdict(list)
    for task, name in rows:
        grouped[task.plan_id].append({**task_snapshot(task), "route_id": task.route_id, "item_name": name,
                                      "metrics": metrics[task.id], "material_flows": flows.get(task.id, [])})
    receipts = defaultdict(list)
    task_items = {task.id: task.plan_id for task, _ in rows}
    for row in warehouse_receipts(session, ids):
        receipts[task_items[row["source_task_id"]]].append(row)
    return grouped, receipts


def _board_products(session, items):
    labels = material_labels_projection()
    materials = defaultdict(list)
    names = {}
    query = select(
        OperationTask.plan_id, labels.c.product_name, labels.c.item_code, labels.c.item_name,
    ).join_from(OperationTask, labels, and_(
        labels.c.product_code == OperationTask.product_code, labels.c.version == OperationTask.version,
        labels.c.item_code == OperationTask.item_code,
    )).where(OperationTask.plan_type == "production", OperationTask.plan_id.in_(items.keys())).distinct()
    for item_id, name, code, label in session.execute(query):
        names[item_id] = name
        materials[item_id].append({"item_code": code, "item_name": label})
    lines = order_quantities_projection()
    quantities = dict(session.execute(select(lines.c.id, lines.c.quantity).where(
        lines.c.id.in_({item["order_item_id"] for item in items.values()}),
    )).all())
    for item_id, item in items.items():
        if item_id not in names or item["order_item_id"] not in quantities:
            raise DomainError("board_item_changed", "计划明细缺少物料或订单信息", status_code=409)
        item.update(product_name=names[item_id], materials=materials[item_id],
                    order_quantity=quantities[item["order_item_id"]])


def production_board(session, *, page, plan_no=None, order_no=None, before_no=None):
    orders = order_dates_projection()
    query = select(ProductionPlan, orders.c.customer_code).join(
        orders, orders.c.order_no == ProductionPlan.order_no,
    ).where(ProductionPlan.status.in_(("published", "completed")))
    if plan_no is not None:
        query = query.where(ProductionPlan.no == plan_no)
    if order_no is not None:
        query = query.where(ProductionPlan.order_no == order_no)
    size = 20
    query, total = numbered_query(session, query, (ProductionPlan.no,), page, size, has_cursor=before_no is not None)
    if before_no is not None:
        query = query.where(ProductionPlan.no < before_no)
    rows = session.execute(query.order_by(ProductionPlan.no.desc()).limit(size)).all()
    plans = _serialize_plans(session, "production", [head for head, _ in rows])
    for plan, (_, code) in zip(plans, rows, strict=True):
        plan["customer_code"] = code
    if plans:
        _board_products(session, {item["id"]: item for plan in plans for item in plan["items"]})
    return {"data": plans, "total": total}


def list_production_progress(session, kind, *, page_number=None, plan_no=None, order_no=None, item_id=None, status=None,
                             before_no=None, limit=20):
    model, item, _ = PLAN_MODELS[kind]
    if kind == "stocking" and order_no is not None:
        raise DomainError("stocking_order_not_applicable", "备料计划没有客户订单")
    query = select(model).where(model.status.in_(("published", "completed")))
    if plan_no is not None:
        query = query.where(model.no == plan_no)
    if order_no is not None:
        query = query.where(ProductionPlan.order_no == order_no)
    if item_id is not None:
        query = query.where(select(item.id).where(item.id == item_id, item.plan_no == model.no).exists())
    if status is not None:
        query = query.where(model.status == status)
    query, total = numbered_query(session, query, (model.no,), page_number, limit, has_cursor=before_no is not None)
    if before_no is not None:
        query = query.where(model.no < before_no)
    heads = list(session.scalars(query.order_by(model.no.desc()).limit(limit + 1)))
    plans = _serialize_plans(session, kind, heads[:limit])
    ids = {row["id"] for plan in plans for row in plan["items"] if item_id in (None, row["id"])}
    tasks, receipts = progress_tasks(session, kind, ids) if ids else ({}, {})
    for plan in plans:
        plan["items"] = [{**row, "tasks": tasks.get(row["id"], []), "warehouse_receipts": receipts.get(row["id"], [])}
                         for row in plan["items"] if row["id"] in ids]
    return {"data": plans, "total": total, "next_before_no": heads[limit - 1].no if len(heads) > limit else None}


def list_order_progress(session, *, page_number=None, order_no=None, before_no=None, limit=20):
    orders = order_dates_projection()
    query = select(orders).where(select(ProductionPlan.no).where(
        ProductionPlan.order_no == orders.c.order_no, ProductionPlan.status.in_(("published", "completed")),
    ).exists())
    if order_no is not None:
        query = query.where(orders.c.order_no == order_no)
    query, count = numbered_query(session, query, (orders.c.order_no,), page_number, limit, has_cursor=before_no is not None)
    if before_no is not None:
        query = query.where(orders.c.order_no < before_no)
    rows = [dict(row) for row in session.execute(query.order_by(orders.c.order_no.desc()).limit(limit + 1)).mappings()]
    page = rows[:limit]
    numbers = {row["order_no"] for row in page}
    item_ids = select(ProductionPlanItem.id).join(ProductionPlan, ProductionPlan.no == ProductionPlanItem.plan_no).where(
        ProductionPlan.order_no.in_(numbers), ProductionPlan.status.in_(("published", "completed")),
    )
    completed = completion_statement("production", item_ids).subquery()
    totals = {row.order_no: row for row in session.execute(select(
        ProductionPlan.order_no, func.count(func.distinct(ProductionPlan.no)).label("plan_count"),
        func.sum(ProductionPlanItem.quantity).label("planned_quantity"),
        func.sum(func.coalesce(completed.c.completed_quantity, 0)).label("completed_quantity"),
    ).join(ProductionPlanItem, ProductionPlanItem.plan_no == ProductionPlan.no).outerjoin(
        completed, completed.c.plan_id == ProductionPlanItem.id,
    ).where(ProductionPlan.order_no.in_(numbers), ProductionPlan.status.in_(("published", "completed"))).group_by(
        ProductionPlan.order_no,
    ))}
    for row in page:
        total = totals[row["order_no"]]
        row.update(plan_count=int(total.plan_count), planned_quantity=int(total.planned_quantity),
                   completed_quantity=int(total.completed_quantity))
    return {"data": page, "total": count, "next_before_no": page[-1]["order_no"] if len(rows) > limit else None}


_POSITION_FIELDS = (
    "warehouse_code", "department_code", "task_id", "source_task_id", "target_task_id",
    "source_warehouse_code", "target_warehouse_code", "processing_worker_code", "inspection_worker_code",
    "work_status", "document_no", "plan_type", "plan_id", "plan_no", "order_no", "plan_status",
    "source_department_code", "target_department_code", "target_stock_id", "operation_node_code", "document_type", "document_sent",
)


def _on_document():
    rows = document_lines(pending_only=True)
    line = rows.c
    return select(
        line.position_id.label("id"), line.move_no, line.target_stock_id, line.stock_id,
        line.target_task_id, line.target_warehouse_code,
        StockInOperation.task_id.label("source_task_id"), StockInWarehouse.warehouse_code.label("source_warehouse_code"),
        func.coalesce(StockInOperation.progress_id, StockInWarehouse.progress_id).label("progress_id"),
        func.coalesce(StockInOperation.quality_status, StockInWarehouse.quality_status).label("quality_status"),
        line.reserved_quantity.label("quantity"),
    ).select_from(rows).outerjoin(
        StockInOperation, StockInOperation.id == line.source_stock_in_operation_id,
    ).outerjoin(StockInWarehouse, StockInWarehouse.id == line.source_stock_in_warehouse_id).subquery()


def current_material_query(session, actor, location_type):
    on_document = location_type == "document"
    position_rows = _on_document() if on_document else {"operation": StockInOperation, "warehouse": StockInWarehouse}[location_type]
    model = position_rows.c if on_document else position_rows
    quantity = model.quantity if on_document else model.quantity - model.reserved_quantity
    position = dict.fromkeys(_POSITION_FIELDS)
    if location_type == "operation":
        tasks = task_plan_statement(*OperationTask.__table__.c).subquery()
        position.update(node_code=tasks.c.node_code, frozen=tasks.c.frozen, task_id=model.task_id, department_code=model.department_code,
                        operation_node_code=tasks.c.operation_node_code,
                        processing_worker_code=model.processing_worker_code, inspection_worker_code=model.inspection_worker_code,
                        work_status=model.work_status,
                        plan_type=tasks.c.plan_type, plan_id=tasks.c.plan_id, plan_no=tasks.c.plan_no,
                        order_no=tasks.c.order_no, plan_status=tasks.c.status)
    elif location_type == "warehouse":
        position.update(warehouse_code=model.warehouse_code, department_code=WarehouseBin.department_code)
    else:
        headers = document_headers()
        head = headers.c
        position.update(source_task_id=model.source_task_id, target_task_id=model.target_task_id,
                        source_warehouse_code=model.source_warehouse_code, target_warehouse_code=model.target_warehouse_code,
                        document_no=head.no, document_type=head.move_type, document_sent=head.sent_at.is_not(None),
                        source_department_code=head.from_department_code,
                        target_department_code=head.to_department_code, target_stock_id=model.target_stock_id)
    labels = material_labels_projection()
    fields = [literal(None).label(key) if value is None else value.label(key) for key, value in position.items()]
    query = select(
        model.id, literal(location_type).label("location_type"), Stock.id.label("stock_id"),
        Stock.product_code, Stock.version, Stock.edition, Stock.item_code, labels.c.item_name,
        model.progress_id, model.quality_status, quantity.label("quantity"),
        literal(0).label("reserved_quantity"),
        *fields,
    ).select_from(position_rows).join(Stock, Stock.id == model.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).where(quantity > 0)
    if location_type == "operation":
        return query.join(tasks, tasks.c.id == model.task_id).where(operation_stock_visibility(session, actor))
    if location_type == "warehouse":
        query = query.join(WarehouseBin, WarehouseBin.code == model.warehouse_code)
        return query if actor.actor_role == "planner" else query.where(WarehouseBin.department_code == actor.department_code)
    return query.join(headers, head.no == model.move_no).where(head.received_at.is_(None),
                                                               document_scope(session, actor, head))


def _transfer_batches(session, actor, ids):
    source, line, result = StockSourceBalance, OperationLedgerLine, InspectionResult
    available = select(
        source.stock_in_operation_id.label("balance_id"), line.ledger_no,
        func.sum(source.remaining_quantity - source.reserved_quantity).label("quantity"),
    ).join(line, line.id == source.source_ledger_line_id).where(
        source.stock_in_operation_id.in_(ids), source.remaining_quantity > source.reserved_quantity,
    ).group_by(source.stock_in_operation_id, line.ledger_no).cte()

    # Direct results originate at processing. Process QC material originates at the actual return receipt.
    receipts = select(
        MaterialMove.received_ledger_no.label("ledger_no"), MaterialMoveLine.inspection_result_no.label("no"),
    ).join(MaterialMoveLine, MaterialMoveLine.move_no == MaterialMove.no).where(
        MaterialMove.received_ledger_no.in_(select(available.c.ledger_no)),
        MaterialMove.move_type == "passed_transfer", MaterialMove.received_at.is_not(None),
        MaterialMoveLine.result_type == "passed",
    ).distinct().subquery()
    balance = StockInOperation
    return select(available.c.balance_id, result.no, available.c.quantity, OperationTask, Stock).select_from(
        available,
    ).join(balance, balance.id == available.c.balance_id).join(
        OperationTask, OperationTask.id == balance.task_id,
    ).join(Stock, Stock.id == balance.stock_id).outerjoin(
        receipts, receipts.c.ledger_no == available.c.ledger_no,
    ).join(result, or_(
        and_(result.inspection_no.is_(None), result.created_ledger_no == available.c.ledger_no,
             result.passed_quantity == available.c.quantity),
        and_(result.no == receipts.c.no, returned_quantity(result.no, "passed") == available.c.quantity),
    )).where(result.task_id == balance.task_id, result.stock_id == balance.stock_id,
             result_visibility(session, actor)).order_by(result.no)


def _attach_transfers(session, actor, rows, progresses, resolve):
    candidates = {}
    for row in rows:
        row.update(transfer_targets=[], transfer_batches=[])
        if row["location_type"] != "operation":
            continue
        node, frozen = row.pop("node_code"), row.pop("frozen")
        if (resolve and actor.actor_role == "production" and p.HANDOFF_CREATE in actor.permissions
                and row["department_code"] == actor.department_code and row["plan_status"] == "published"
                and not frozen and row["work_status"] == "idle" and row["quality_status"] == "passed"
                and not row["processing_worker_code"] and not row["inspection_worker_code"]
                and node in progresses[row["progress_id"]].completed_operations):
            candidates[row["id"]] = row
    if not candidates:
        return
    for balance_id, number, quantity, task, stock in session.execute(_transfer_batches(session, actor, candidates.keys())):
        row = candidates[balance_id]
        if not row["transfer_batches"]:
            row["transfer_targets"] = resolve(task, stock, progresses[row["progress_id"]], int(quantity))
        if row["transfer_targets"]:
            row["transfer_batches"].append({"result_no": number, "quantity": int(quantity)})


def list_current_materials(session, actor, *, transfer_targets=None, page_number=None, location_type, cursor=None, limit=50,
                           task_id=None, warehouse_code=None, qc_result=None):
    if actor.actor_role not in {"planner", "production"}:
        raise DomainError("material_reader_denied", "只能由PMC或负责部门文员查看物料", status_code=403)
    permission = p.STOCK_VIEW if actor.actor_role == "planner" or location_type == "warehouse" else (
        p.HANDOFF_VIEW if location_type == "document" else p.MATERIAL_VIEW)
    p.require_grant(actor.permissions, permission)
    query = current_material_query(session, actor, location_type)
    if qc_result is not None:
        if location_type != "operation" or actor.department_code != "qc" or actor.actor_role != "production":
            raise DomainError("material_qc_filter_invalid", "检验结果筛选仅适用于品质部工序内物料")
        # 待检料可能保留上游的合格标记，须同时匹配判定后的作业状态。
        work_status = {"passed": "idle", "scrap": "pending_scrap"}[qc_result]
        query = query.where(StockInOperation.quality_status == qc_result, StockInOperation.work_status == work_status)
    if task_id is not None:
        if location_type != "operation":
            raise DomainError("material_task_filter_invalid", "当前任务筛选只适用于工序内物料")
        query = query.where(StockInOperation.task_id == task_id)
    if warehouse_code is not None:
        if location_type != "warehouse":
            raise DomainError("material_warehouse_filter_invalid", "当前仓位筛选只适用于在仓物料")
        query = query.where(StockInWarehouse.warehouse_code == warehouse_code)
    rows, following, total = read_list_page(session, query, ("id",), page_number=page_number, cursor=cursor, limit=limit)
    progresses = read_stock_progress(session, {row["progress_id"] for row in rows})
    _attach_transfers(session, actor, rows, progresses, transfer_targets)
    codes = {code for progress in progresses.values() for code in progress.completed_processes}
    names = {}
    if codes:
        processes = staff_labels_projection("processes")
        names = dict(session.execute(select(processes.c.code, processes.c.name).where(processes.c.code.in_(codes))).all())
    for row in rows:
        progress = progresses[row["progress_id"]]
        row.update(
            available_quantity=0 if location_type == "document" else row["quantity"],
            entry_point_code=progress.entry_point_code, process_task_id=progress.process_task_id,
            completed_operations=sorted(progress.completed_operations),
            completed_processes=[{"process_code": code, "process_name": names[code]}
                                 for code in sorted(progress.completed_processes)],
        )
    return {"data": rows, "total": total, "next_cursor": following}


def list_stock_summary(session, actor, *, page_number=None, cursor=None, limit=50):
    p.require_grant(actor.permissions, p.STOCK_VIEW)
    if actor.actor_role != "planner":
        raise DomainError("stock_total_denied", "全厂物料总量仅限有库存权限的PMC查看", status_code=403)
    labels = material_labels_projection()
    query = select(Stock.id, Stock.product_code, Stock.version, Stock.edition, Stock.item_code,
                   labels.c.item_name, Stock.quantity).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).where(Stock.quantity > 0)
    rows, following, total = read_list_page(session, query, ("id",), page_number=page_number, cursor=cursor, limit=limit)
    return {"data": rows, "total": total, "next_cursor": following}
