"""Paged actual plan progress and current stock; no clerk-position reconstruction."""

from collections import defaultdict

from domain import permissions as p
from sqlalchemy import and_, func, literal, select

from modules.customer_orders.rebuilt_order_api import order_dates_projection
from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    MaterialHandoff,
    MaterialHandoffLine,
    Stock,
    StockInOperation,
    StockInTransit,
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
from modules.planning.rebuilt_read_paging import read_page
from modules.planning.rebuilt_record_scope import (
    handoff_visibility,
    operation_stock_visibility,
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


def list_production_progress(session, kind, *, plan_no=None, order_no=None, item_id=None, status=None,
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
    if before_no is not None:
        query = query.where(model.no < before_no)
    heads = list(session.scalars(query.order_by(model.no.desc()).limit(limit + 1)))
    plans = _serialize_plans(session, kind, heads[:limit])
    ids = {row["id"] for plan in plans for row in plan["items"] if item_id in (None, row["id"])}
    tasks, receipts = progress_tasks(session, kind, ids) if ids else ({}, {})
    for plan in plans:
        plan["items"] = [{**row, "tasks": tasks.get(row["id"], []), "warehouse_receipts": receipts.get(row["id"], [])}
                         for row in plan["items"] if row["id"] in ids]
    return {"data": plans, "next_before_no": heads[limit - 1].no if len(heads) > limit else None}


def list_order_progress(session, *, order_no=None, before_no=None, limit=20):
    orders = order_dates_projection()
    query = select(orders).where(select(ProductionPlan.no).where(
        ProductionPlan.order_no == orders.c.order_no, ProductionPlan.status.in_(("published", "completed")),
    ).exists())
    if order_no is not None:
        query = query.where(orders.c.order_no == order_no)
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
    return {"data": page, "next_before_no": page[-1]["order_no"] if len(rows) > limit else None}


_POSITION_FIELDS = (
    "warehouse_code", "department_code", "task_id", "source_task_id", "target_task_id",
    "source_warehouse_code", "target_warehouse_code", "processing_worker_code", "inspection_worker_code",
    "work_status", "current_step_no", "handoff_no", "plan_type", "plan_id", "plan_no", "order_no", "plan_status",
    "source_department_code", "target_department_code", "target_stock_id",
)


def current_material_query(session, actor, location_type):
    model = {"operation": StockInOperation, "warehouse": StockInWarehouse, "transit": StockInTransit}[location_type]
    position = dict.fromkeys(_POSITION_FIELDS)
    if location_type == "operation":
        tasks = task_plan_statement(*OperationTask.__table__.c).subquery()
        position.update(task_id=model.task_id, department_code=model.department_code,
                        processing_worker_code=model.processing_worker_code, inspection_worker_code=model.inspection_worker_code,
                        work_status=model.work_status, current_step_no=model.current_step_no,
                        plan_type=tasks.c.plan_type, plan_id=tasks.c.plan_id, plan_no=tasks.c.plan_no,
                        order_no=tasks.c.order_no, plan_status=tasks.c.status)
    elif location_type == "warehouse":
        position.update(warehouse_code=model.warehouse_code, department_code=WarehouseBin.department_code)
    else:
        position.update(source_task_id=model.source_task_id, target_task_id=model.target_task_id,
                        source_warehouse_code=model.source_warehouse_code, target_warehouse_code=model.target_warehouse_code,
                        handoff_no=MaterialHandoff.no, source_department_code=MaterialHandoff.from_department_code,
                        target_department_code=MaterialHandoff.to_department_code, target_stock_id=MaterialHandoffLine.target_stock_id)
    labels = material_labels_projection()
    fields = [literal(None).label(key) if value is None else value.label(key) for key, value in position.items()]
    query = select(
        model.id, literal(location_type).label("location_type"), Stock.id.label("stock_id"),
        Stock.product_code, Stock.version, Stock.edition, Stock.item_code, labels.c.item_name,
        model.progress_id, model.quality_status, model.quantity,
        (literal(0) if location_type == "transit" else model.reserved_quantity).label("reserved_quantity"),
        *fields,
    ).select_from(model).join(Stock, Stock.id == model.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).where(model.quantity > 0)
    if location_type == "operation":
        return query.join(tasks, tasks.c.id == model.task_id).where(operation_stock_visibility(session, actor))
    if location_type == "warehouse":
        query = query.join(WarehouseBin, WarehouseBin.code == model.warehouse_code)
        return query if actor.actor_role == "planner" else query.where(WarehouseBin.department_code == actor.department_code)
    return query.join(MaterialHandoffLine, MaterialHandoffLine.id == model.handoff_line_id).join(
        MaterialHandoff, MaterialHandoff.no == MaterialHandoffLine.handoff_no,
    ).where(handoff_visibility(session, actor))


def list_current_materials(session, actor, *, location_type, cursor=None, limit=50, task_id=None, warehouse_code=None):
    if actor.actor_role not in {"planner", "production"} or actor.position == "worker":
        raise DomainError("material_reader_denied", "只能由PMC或负责部门文员查看物料", status_code=403)
    permission = p.STOCK_VIEW if actor.actor_role == "planner" or location_type == "warehouse" else (
        p.HANDOFF_VIEW if location_type == "transit" else p.MATERIAL_VIEW)
    p.require_grant(actor.permissions, permission)
    query = current_material_query(session, actor, location_type)
    if task_id is not None:
        if location_type != "operation":
            raise DomainError("material_task_filter_invalid", "当前任务筛选只适用于工序内物料")
        query = query.where(StockInOperation.task_id == task_id)
    if warehouse_code is not None:
        if location_type != "warehouse":
            raise DomainError("material_warehouse_filter_invalid", "当前仓位筛选只适用于在仓物料")
        query = query.where(StockInWarehouse.warehouse_code == warehouse_code)
    rows, following = read_page(session, query, ("id",), cursor=cursor, limit=limit)
    progresses = read_stock_progress(session, {row["progress_id"] for row in rows})
    for row in rows:
        progress = progresses[row["progress_id"]]
        row.update(
            available_quantity=row["quantity"] - row["reserved_quantity"],
            entry_point_code=progress.entry_point_code, process_task_id=progress.process_task_id,
            completed_operations=sorted(progress.completed_operations),
            completed_processes=[{"step_no": step, "process_code": code} for step, code in sorted(
                progress.completed_processes, key=lambda value: (value[0] or 0, value[1]))],
        )
    return {"data": rows, "next_cursor": following}


def list_stock_summary(session, actor, *, cursor=None, limit=50):
    p.require_grant(actor.permissions, p.STOCK_VIEW)
    if actor.actor_role != "planner":
        raise DomainError("stock_total_denied", "全厂物料总量仅限有库存权限的PMC查看", status_code=403)
    labels = material_labels_projection()
    query = select(Stock.id, Stock.product_code, Stock.version, Stock.edition, Stock.item_code,
                   labels.c.item_name, Stock.quantity).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).where(Stock.quantity > 0)
    rows, following = read_page(session, query, ("id",), cursor=cursor, limit=limit)
    return {"data": rows, "next_cursor": following}
