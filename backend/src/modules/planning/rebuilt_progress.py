"""Paged actual plan progress and current stock; no clerk-position reconstruction."""

from collections import defaultdict

from domain import permissions as p
from sqlalchemy import and_, case, func, literal, or_, select

from modules.customer_orders.rebuilt_order_api import order_dates_projection, order_line_projection, order_quantities_projection
from modules.engineering.rebuilt_planning_api import (
    machining_operation_names, material_labels_projection, process_set_members_projection,
)
from modules.planning.rebuilt_operation_access import freeze_transfer_available
from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.rebuilt_document_feed import active_document_items, document_headers
from modules.planning.rebuilt_inbound import transfer_credits
from modules.planning.rebuilt_quality_materials import direct_scrap_results, repair_scrap_quantities
from modules.planning.rebuilt_read_paging import numbered_query, read_list_page
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    Stock,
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
    task_neighbors,
    task_plan_statement,
    task_snapshot,
)
from modules.planning.rebuilt_progress_facts import (
    task_flow_quantities,
    task_metrics,
    warehouse_receipts,
)
from modules.planning.rebuilt_warehouse_scope import allowed_bin
from modules.planning.rebuilt_record_scope import (
    document_scope,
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
    details = _order_progress_lines(session, {row["order_no"] for row in page})
    for row in page:
        lines = details[row["order_no"]]
        numbers = sorted({no for line in lines for no in line["plan_nos"]})
        row.update(lines=lines, plan_nos=numbers, plan_count=len(numbers),
                   planned_quantity=sum(line["planned_quantity"] for line in lines),
                   completed_quantity=sum(line["completed_quantity"] for line in lines))
    return {"data": page, "total": count, "next_before_no": page[-1]["order_no"] if len(rows) > limit else None}


def _order_progress_lines(session, numbers):
    grouped = defaultdict(list)
    if not numbers:
        return grouped
    lines = order_line_projection(numbers).c
    item = ProductionPlanItem
    items = select(item.id, item.order_item_id, item.plan_no, item.quantity, ProductionPlan.source_plan_no).join(
        ProductionPlan, ProductionPlan.no == item.plan_no,
    ).where(ProductionPlan.order_no.in_(numbers), ProductionPlan.status.in_(("published", "completed"))).subquery()
    completed = completion_statement("production", select(items.c.id)).subquery()
    # 同一订单行可在一张计划内拆成多个版本，先按计划号合计。
    plans = select(
        items.c.order_item_id, items.c.plan_no, items.c.source_plan_no,
        func.sum(items.c.quantity).label("planned_quantity"),
        func.sum(completed.c.completed_quantity).label("completed_quantity"),
    ).outerjoin(completed, completed.c.plan_id == items.c.id).group_by(
        items.c.order_item_id, items.c.plan_no, items.c.source_plan_no,
    ).subquery().c
    totals = select(
        plans.order_item_id,
        func.jsonb_object_agg(plans.plan_no, plans.planned_quantity).label("plan_quantities"),
        func.jsonb_object_agg(plans.plan_no, plans.source_plan_no).filter(
            plans.source_plan_no.is_not(None),
        ).label("source_plan_nos"),
        func.sum(plans.planned_quantity).filter(plans.source_plan_no.is_(None)).label("planned_quantity"),
        func.sum(plans.completed_quantity).label("completed_quantity"),
    ).group_by(plans.order_item_id).subquery()
    query = select(
        lines.order_no, lines.order_line_no, lines.customer_product_code, lines.quantity, lines.delivered_quantity,
        totals.c.plan_quantities, totals.c.source_plan_nos, totals.c.planned_quantity, totals.c.completed_quantity,
    ).outerjoin(totals, totals.c.order_item_id == lines.id).order_by(lines.order_no, lines.id)
    for line in session.execute(query):
        grouped[line.order_no].append({
            "order_line_no": line.order_line_no, "customer_product_code": line.customer_product_code,
            "quantity": line.quantity, "delivered_quantity": line.delivered_quantity,
            "plan_nos": sorted(line.plan_quantities or {}), "plan_quantities": line.plan_quantities or {},
            "source_plan_nos": line.source_plan_nos or {},
            "planned_quantity": int(line.planned_quantity or 0), "completed_quantity": int(line.completed_quantity or 0),
        })
    return grouped


_POSITION_FIELDS = (
    "warehouse_code", "department_code", "task_id", "source_task_id", "target_task_id",
    "source_warehouse_code", "target_warehouse_code", "processing_worker_code", "inspection_worker_code",
    "work_status", "document_no", "plan_type", "plan_id", "plan_no", "order_no", "plan_status",
    "source_department_code", "target_department_code", "target_stock_id", "operation_node_code", "document_type", "document_sent",
)


def _on_document():
    rows = active_document_items()
    line = rows.c
    positions = select(
        line.position_id.label("id"), line.balance_id, line.balance_quantity, line.move_no, line.target_stock_id, line.stock_id,
        line.target_task_id, line.target_warehouse_code,
        StockInOperation.task_id.label("source_task_id"), StockInWarehouse.warehouse_code.label("source_warehouse_code"),
        func.coalesce(StockInOperation.progress_id, StockInWarehouse.progress_id).label("progress_id"),
        func.coalesce(StockInOperation.quality_status, StockInWarehouse.quality_status).label("quality_status"),
        line.source_stock_in_operation_id, line.source_stock_in_warehouse_id, line.target_progress_id,
        line.document_quantity.label("quantity"),
    ).select_from(rows).outerjoin(
        StockInOperation, StockInOperation.id == line.source_stock_in_operation_id,
    ).outerjoin(StockInWarehouse, StockInWarehouse.id == line.source_stock_in_warehouse_id).subquery()
    dimensions = [column for column in positions.c if column.key not in {"id", "quantity"}]
    # A balance shared by several source positions must not repeat its total on each row.
    quantity = case(
        (func.count().over(partition_by=positions.c.balance_id) == 1, positions.c.balance_quantity),
        else_=func.sum(positions.c.quantity),
    )
    return select(func.min(positions.c.id).label("id"), *dimensions,
                  quantity.label("quantity")).group_by(*dimensions).subquery()


def current_material_query(session, actor, location_type):
    on_document = location_type == "document"
    position_rows = _on_document() if on_document else {"operation": StockInOperation, "warehouse": StockInWarehouse}[location_type]
    model = position_rows.c if on_document else position_rows
    quantity = model.quantity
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
        tasks = task_plan_statement(OperationTask.id).subquery()
        position["frozen"] = func.coalesce(tasks.c.frozen, False)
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
        Stock.product_code, Stock.version, Stock.edition, Stock.item_code, labels.c.item_name, labels.c.product_name,
        model.progress_id, model.quality_status, quantity.label("quantity"),
        *fields,
    ).select_from(position_rows).join(Stock, Stock.id == model.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).where(quantity > 0)
    if location_type == "operation":
        return query.join(tasks, tasks.c.id == model.task_id).where(operation_stock_visibility(session, actor))
    if location_type == "warehouse":
        query = query.join(WarehouseBin, WarehouseBin.code == model.warehouse_code)
        return query if actor.actor_role == "planner" else query.where(
            WarehouseBin.department_code == actor.department_code, allowed_bin(actor, WarehouseBin.code),
        )
    return query.join(headers, head.no == model.move_no).outerjoin(
        tasks, tasks.c.id == func.coalesce(model.source_task_id, model.target_task_id),
    ).where(head.received_at.is_(None), head.reversed_by.is_(None),
            document_scope(session, actor, head))


def _attach_scrap(session, actor, rows):
    if actor.actor_role != "production" or actor.department_code == "qc" or p.SCRAP_IN not in actor.permissions:
        return
    candidates = {row["id"]: row for row in rows if row["work_status"] == "pending_scrap"}
    if candidates:
        for item in direct_scrap_results(session, actor, balances=candidates):
            row = candidates[item.balance_id]
            row.setdefault("scrap_result_nos", []).append(item.result_no)
            row["scrap_quantity"] = row.get("scrap_quantity", 0) + int(item.quantity)
        if actor.department_code == "assembly":
            for balance_id, quantity in repair_scrap_quantities(session, actor, candidates):
                candidates[balance_id]["scrap_quantity"] = int(quantity)


def _attach_freeze_transfers(session, actor, rows, progresses):
    if actor.actor_role != "production" or p.FREEZE_TRANSFER not in actor.permissions:
        return
    eligible = []
    for row in rows:
        if row["department_code"] == actor.department_code and freeze_transfer_available(
            department=row["department_code"], plan_type=row["plan_type"], status=row["plan_status"],
            frozen=row["frozen"], work_status=row["work_status"], quality=row["quality_status"],
            worker=row["processing_worker_code"], inspector=row["inspection_worker_code"],
        ):
            eligible.append((row, progresses[row["progress_id"]]))
    names = machining_operation_names(session, {
        (spec.route_id, code) for _, spec in eligible for code in spec.completed_operations
    })
    for row, spec in eligible:
        row["can_freeze_transfer"] = True
        row["completed_operation_names"] = [names[spec.route_id, code] for code in sorted(spec.completed_operations)
                                            if (spec.route_id, code) in names]


def _attach_transfers(session, actor, rows, progresses, resolve):
    candidates = {}
    for row in rows:
        row.update(transfer_targets=[], transfer_quantity=0)
        if row["location_type"] != "operation":
            continue
        node = row.pop("node_code")
        if (resolve and actor.actor_role == "production" and p.HANDOFF_CREATE in actor.permissions
                and row["department_code"] == actor.department_code and row["plan_status"] == "published"
                and row["work_status"] == "idle" and row["quality_status"] == "passed"
                and not row["processing_worker_code"] and not row["inspection_worker_code"]
                and node in progresses[row["progress_id"]].completed_operations):
            candidates[row["id"]] = row
    if not candidates:
        return
    credits = transfer_credits(session, actor, candidates.keys()).subquery()
    totals = select(credits.c.balance_id, func.sum(credits.c.quantity).label("quantity")).group_by(
        credits.c.balance_id,
    ).subquery()
    query = select(totals, OperationTask, Stock).join_from(
        totals, StockInOperation, StockInOperation.id == totals.c.balance_id,
    ).join(OperationTask, OperationTask.id == StockInOperation.task_id).join(Stock, Stock.id == StockInOperation.stock_id)
    for balance_id, quantity, task, stock in session.execute(query):
        row = candidates[balance_id]
        row["transfer_targets"] = resolve(task, stock, progresses[row["progress_id"]], int(quantity))
        if row["transfer_targets"]:
            row["transfer_quantity"] = int(quantity)


def list_current_materials(session, actor, *, transfer_targets=None, page_number=None, location_type, cursor=None, limit=50,
                           task_id=None, warehouse_code=None, qc_result=None):
    if actor.actor_role not in {"planner", "production"}:
        raise DomainError("material_reader_denied", "只能由PMC或负责部门文员查看物料", status_code=403)
    permission = {"warehouse": p.STOCK_VIEW, "document": p.DOCUMENT_MATERIAL}.get(location_type, p.MATERIAL_VIEW)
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
    if location_type == "document":
        bin_codes = {row[key] for row in rows for key in ("source_warehouse_code", "target_warehouse_code") if row[key]}
        if bin_codes:
            bins = dict(session.execute(
                select(WarehouseBin.code, WarehouseBin.name).where(WarehouseBin.code.in_(bin_codes))
            ).all())
            for row in rows:
                row["source_warehouse_name"] = bins.get(row["source_warehouse_code"])
                row["target_warehouse_name"] = bins.get(row["target_warehouse_code"])
    if location_type == "operation":
        _attach_scrap(session, actor, rows)
        _attach_freeze_transfers(session, actor, rows, progresses)
    _attach_transfers(session, actor, rows, progresses, transfer_targets)
    neighbors = task_neighbors(session, {row["task_id"] for row in rows if row["task_id"]})
    codes = {code for progress in progresses.values() for code in progress.completed_processes}
    steps = {}
    task_ids = {progress.process_task_id for progress in progresses.values() if progress.completed_processes}
    if task_ids:
        members = process_set_members_projection()
        steps = {(task_id, code): step for task_id, code, step in session.execute(
            select(OperationTask.id, members.c.process_code, members.c.step_no)
            .join_from(OperationTask, members, OperationTask.process_set_id == members.c.process_set_id)
            .where(OperationTask.id.in_(task_ids))
        )}
    names = {}
    if codes:
        processes = staff_labels_projection("processes")
        names = dict(session.execute(select(processes.c.code, processes.c.name).where(processes.c.code.in_(codes))).all())
    for row in rows:
        progress = progresses[row["progress_id"]]
        row.update(
            **neighbors.get(row["task_id"], {"upstream": [], "downstream": []}),
            entry_point_code=progress.entry_point_code, process_task_id=progress.process_task_id,
            completed_operations=sorted(progress.completed_operations),
            completed_processes=[{"process_code": code, "process_name": names[code]}
                                 for code in sorted(progress.completed_processes,
                                                    key=lambda code: steps.get((progress.process_task_id, code), 0))],
        )
    return {"data": rows, "total": total, "next_cursor": following}


def list_stock_summary(session, actor, *, page_number=None, cursor=None, limit=50):
    p.require_grant(actor.permissions, p.STOCK_SUMMARY)
    if actor.actor_role != "planner":
        raise DomainError("stock_total_denied", "仅 PMC 可查看全厂总量", status_code=403)
    labels = material_labels_projection()
    query = select(Stock.id, Stock.product_code, Stock.version, Stock.edition, Stock.item_code,
                   labels.c.item_name, labels.c.product_name, Stock.quantity).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).where(Stock.quantity > 0)
    rows, following, total = read_list_page(session, query, ("id",), page_number=page_number, cursor=cursor, limit=limit)
    return {"data": rows, "total": total, "next_cursor": following}
