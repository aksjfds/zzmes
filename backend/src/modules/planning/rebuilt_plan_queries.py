"""Plans and actual tasks; page first, then batch-load related facts."""

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import aggregate_order_by

from domain.production_scope import workshop_scope
from modules.customer_orders.rebuilt_order_api import order_dates_projection, order_statuses
from modules.engineering.node_api import permitted_nodes, processing_node_scopes
from modules.engineering.rebuilt_planning_api import (
    material_labels_projection,
    operation_neighbors,
    part_names_by_codes,
    process_set_summary_projection,
    product_names_by_codes,
)
from modules.errors import DomainError
from modules.organization.planning_catalog import process_scope, staff_labels_projection
from modules.planning.rebuilt_purchase_facts import purchase_totals
from modules.planning.rebuilt_document_feed import move_received_quantity
from modules.planning.rebuilt_read_paging import numbered_query
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    Stock,
    StockInOperation,
    StockProgress,
)
from modules.planning.persistence_rebuilt_plans import (
    ProductionPlan,
    ProductionPlanItem,
    StockingPlan,
    StockingPlanItem,
)
from modules.planning.rebuilt_plan_commands import PLAN_MODELS, PlanKind
from modules.planning.rebuilt_progress_facts import task_flow_quantities, task_metrics
from modules.planning.rebuilt_stamp_input import stamp_input_totals, stamp_output_totals


def _completion_counts(session, kind, item_ids):
    if not item_ids:
        return {}
    return {item_id: int(quantity) for item_id, quantity in session.execute(completion_statement(kind, item_ids))}


def completion_statement(kind, item_ids):
    statement = select(OperationTask.plan_id, func.sum(move_received_quantity()).label("completed_quantity")).select_from(OperationTask).join(
        StockInOperation, StockInOperation.task_id == OperationTask.id,
    ).join(MaterialMoveLine, MaterialMoveLine.source_stock_in_operation_id == StockInOperation.id).join(
        MaterialMove, MaterialMove.no == MaterialMoveLine.move_no,
    ).join(Stock, Stock.id == MaterialMoveLine.target_stock_id).join(
        StockProgress, StockProgress.id == MaterialMoveLine.target_progress_id,
    ).where(
        OperationTask.plan_type == kind, OperationTask.plan_id.in_(item_ids),
        MaterialMove.move_type == "warehouse_in", MaterialMove.received_at.is_not(None),
        StockProgress.freeze_task_id.is_(None),
        MaterialMoveLine.target_warehouse_code.is_not(None), MaterialMoveLine.result_type == "passed",
    ).group_by(OperationTask.plan_id)
    finished = Stock.item_code == Stock.product_code
    if kind == "production":
        statement = statement.where(finished)
    else:
        statement = statement.join(StockingPlanItem, StockingPlanItem.id == OperationTask.plan_id).where(or_(
            and_(StockingPlanItem.item_kind == "finished", finished),
            and_(StockingPlanItem.item_kind == "part", Stock.item_code == StockingPlanItem.part_code,
                 StockProgress.entry_point_code == StockingPlanItem.entry_point_code),
        ))
        purchases = purchase_totals()
        totals = purchases.c
        purchased = select(OperationTask.plan_id, totals.accepted).join_from(
            OperationTask, purchases, totals.task_id == OperationTask.id,
        ).join(StockingPlanItem, StockingPlanItem.id == OperationTask.plan_id).where(
            OperationTask.plan_type == kind, OperationTask.plan_id.in_(item_ids),
            StockingPlanItem.item_kind == "part", StockingPlanItem.entry_point_code == OperationTask.node_code,
        )
        receipts = statement.union_all(purchased).subquery()
        return select(receipts.c.plan_id, func.sum(receipts.c.completed_quantity).label("completed_quantity")).group_by(
            receipts.c.plan_id,
        )
    return statement


def _plan_item(item, completed_quantity):
    result = {
        "id": item.id, "product_code": item.product_code, "version": item.version,
        "edition": item.edition, "quantity": item.quantity, "completed_quantity": completed_quantity,
    }
    if isinstance(item, ProductionPlanItem):
        return {**result, "order_item_id": item.order_item_id, "frozen": item.frozen,
                "source_plan_item_id": item.source_plan_item_id}
    return {**result, **{key: getattr(item, key) for key in (
        "item_kind", "part_code", "route_id", "first_node_code", "entry_point_code", "entry_node_code", "qc_node_code",
    )}}


def _serialize_plans(session, kind, plans):
    if not plans:
        return []
    statuses = order_statuses(session, {plan.order_no for plan in plans}) if kind == "production" else {}
    item_model = PLAN_MODELS[kind][1]
    groups = {plan.no: [] for plan in plans}
    statement = select(item_model)
    if kind == "production":
        statement = statement.add_columns(select(ProductionPlan.no).where(
            ProductionPlan.source_plan_no == item_model.plan_no,
        ).exists())
    parents = set()
    items = []
    for row in session.execute(statement.where(
        item_model.plan_no.in_(groups),
    ).order_by(item_model.plan_no, item_model.id)):
        items.append(row[0])
        if kind == "production" and row[1]:
            parents.add(row[0].plan_no)
    counts = _completion_counts(session, kind, {item.id for item in items})
    for item in items:
        groups[item.plan_no].append(_plan_item(item, counts.get(item.id, 0)))
    fields = (
        "no", "status", "note", "revision", "created_by", "created_at", "published_by", "published_at",
        "completed_by", "completed_at", "cancelled_by", "cancelled_at",
    )
    return [{
        "kind": kind, **{key: getattr(plan, key) for key in fields}, "items": groups[plan.no],
        **({"order_no": plan.order_no, "order_status": statuses[plan.order_no],
            "source_plan_no": plan.source_plan_no, "has_supplements": plan.no in parents} if kind == "production" else {}),
    } for plan in plans]


def _schedule_dates(session, kind, item_ids):
    if not item_ids:
        return {}
    task = OperationTask
    query = select(task.plan_id, func.min(task.due_date), func.max(task.due_date)).where(
        task.plan_type == kind, task.plan_id.in_(item_ids), task.due_date.is_not(None),
    ).group_by(task.plan_id)
    return {item_id: (first, last) for item_id, first, last in session.execute(query)}


def _plan_table_rows(session, kind, plans):
    data = _serialize_plans(session, kind, plans)
    items = [item for plan in data for item in plan["items"]]
    names = product_names_by_codes(session, {item["product_code"] for item in items})
    schedule_dates = _schedule_dates(session, kind, [item["id"] for item in items])
    for item in items:
        item["product_name"] = names[item["product_code"]]
        item["first_due_date"], item["last_due_date"] = schedule_dates.get(item["id"], (None, None))
    if kind == "stocking":
        parts = [item for item in items if item["item_kind"] == "part"]
        part_names = part_names_by_codes(session, {(item["product_code"], item["part_code"]) for item in parts})
        for item in parts:
            item["part_name"] = part_names[item["product_code"], item["part_code"]]
    if kind == "production" and data:
        orders = order_dates_projection().c
        dates = {row.order_no: row for row in session.execute(select(
            orders.order_no, orders.order_date, orders.delivery_date,
        ).where(orders.order_no.in_({plan["order_no"] for plan in data})))}
        for plan in data:
            order = dates[plan["order_no"]]
            plan.update(order_date=order.order_date, delivery_date=order.delivery_date)
    return data


def list_rebuilt_plans(session, kind: PlanKind, *, page_number=None, order_no=None, status=None, keyword="", before_no=None, limit=50):
    model, item_model, _ = PLAN_MODELS[kind]
    query = select(model)
    if order_no is not None:
        if kind != "production":
            raise DomainError("stocking_order_not_applicable", "备料计划没有关联客户订单", path="order_no")
        query = query.where(ProductionPlan.order_no == order_no)
    if status is not None:
        query = query.where(model.status == status)
    if term := keyword.strip():
        matches = [model.no.icontains(term, autoescape=True), select(item_model.id).where(
            item_model.plan_no == model.no, item_model.product_code.icontains(term, autoescape=True),
        ).exists()]
        if kind == "production":
            matches.append(ProductionPlan.order_no.icontains(term, autoescape=True))
            matches.append(ProductionPlan.source_plan_no.icontains(term, autoescape=True))
        query = query.where(or_(*matches))
    query, total = numbered_query(session, query, (model.no,), page_number, limit, has_cursor=before_no is not None)
    if before_no is not None:
        query = query.where(model.no < before_no)
    plans = list(session.scalars(query.order_by(model.no.desc()).limit(limit + 1)))
    data = _plan_table_rows(session, kind, plans[:limit])
    return {"data": data,
            "total": total, "next_before_no": plans[limit - 1].no if len(plans) > limit else None}


def get_rebuilt_plan(session, kind, plan_no):
    plan = session.get(PLAN_MODELS[kind][0], plan_no)
    if plan is None:
        raise DomainError("plan_not_found", "计划不存在", status_code=404)
    return {"data": _plan_table_rows(session, kind, [plan])[0]}


def task_snapshot(task):
    return {key: getattr(task, key) for key in (
        "id", "node_code", "preparation_qc_node_code", "operation_node_code", "department_code",
        "item_code", "item_kind", "task_quantity", "due_date", "process_set_id",
    )}


def filter_task_scope(statement, *, scope, allowed_nodes):
    if scope is not None:
        statement = statement.where(OperationTask.department_code == scope)
    if allowed_nodes is not None:
        statement = statement.where(OperationTask.operation_node_code.in_(allowed_nodes))
    return statement


def task_plan_statement(*columns):
    return select(
        *columns, func.coalesce(ProductionPlan.no, StockingPlan.no).label("plan_no"),
        ProductionPlan.order_no, func.coalesce(ProductionPlan.status, StockingPlan.status).label("status"),
        func.coalesce(ProductionPlan.revision, StockingPlan.revision).label("plan_revision"),
        func.coalesce(ProductionPlanItem.frozen, False).label("frozen"),
    ).select_from(OperationTask).outerjoin(ProductionPlanItem, and_(
        OperationTask.plan_type == "production", ProductionPlanItem.id == OperationTask.plan_id,
    )).outerjoin(ProductionPlan, ProductionPlan.no == ProductionPlanItem.plan_no).outerjoin(StockingPlanItem, and_(
        OperationTask.plan_type == "stocking", StockingPlanItem.id == OperationTask.plan_id,
    )).outerjoin(StockingPlan, StockingPlan.no == StockingPlanItem.plan_no).where(
        func.coalesce(ProductionPlan.status, StockingPlan.status).in_(("published", "completed")),
    )


def _task_process_sets(session, set_ids, scope):
    if not set_ids:
        return {}
    members = process_set_summary_projection()
    processes = staff_labels_projection("processes")
    query = select(
        members.c.id, members.c.set_version, func.array_agg(aggregate_order_by(processes.c.name, members.c.step_no)),
        func.array_agg(aggregate_order_by(members.c.inspection_after, members.c.step_no)),
    ).join_from(members, processes, processes.c.code == members.c.process_code).where(
        members.c.id.in_(set_ids),
    ).group_by(members.c.id, members.c.set_version)
    allowed = workshop_scope(scope)
    if allowed is not None:
        # 与配置弹窗一致，不能将部分可见的工艺展示为完整路线。
        query = query.having(func.bool_and(func.coalesce(process_scope(processes.c, allowed), False)))
    result = {}
    labels = {"self": "自检", "OP-QC-LINE": "线检"}
    for key, version, names, inspections in session.execute(query):
        route = []
        for name, inspection in zip(names, inspections, strict=True):
            route.append(name)
            if inspection:
                route.append(labels.get(inspection, inspection.removeprefix("OP-QC-")))
        result[key] = {"set_version": version, "process_names": names, "route_names": route}
    return result


def task_neighbors(session, task_ids):
    if not task_ids:
        return {}
    task, item = OperationTask, StockingPlanItem
    rows = session.execute(select(
        task.id, task.route_id, task.node_code, task.plan_id, item.first_node_code,
    ).outerjoin(item, and_(task.plan_type == "stocking", item.id == task.plan_id))
        .where(task.id.in_(task_ids))).all()
    graph = operation_neighbors(session, {(row.route_id, row.node_code) for row in rows
                                          if row.node_code and not row.first_node_code})
    # A part preparation ends at its own entry, possibly via a separately chosen QC.
    parts = {row.plan_id for row in rows if row.first_node_code}
    steps = {}
    if parts:
        for plan_id, node, operation in session.execute(select(
            task.plan_id, task.node_code, task.operation_node_code,
        ).where(task.plan_type == "stocking", task.plan_id.in_(parts))):
            steps.setdefault(plan_id, {})[node] = operation
    result = {}
    for row in rows:
        before, after = graph.get((row.route_id, row.node_code), ((), ()))
        if row.first_node_code:
            route = steps[row.plan_id]
            if row.node_code == row.first_node_code:
                after = [op for node, op in route.items() if node != row.node_code] or ["OP-WAREHOUSE"]
            else:
                before, after = [route[row.first_node_code]], ["OP-WAREHOUSE"]
        result[row.id] = {"upstream": sorted(before), "downstream": sorted(after)}
    return result


def list_rebuilt_operation_tasks(
    session, *, page_number=None, kind=None, plan_no=None, item_id=None, operation_node_code=None, scope=None,
    order_no=None, keyword="", due_from=None, due_to=None, status=None, after_id=0, limit=50,
):
    if kind is None and (plan_no is not None or item_id is not None):
        raise DomainError("plan_kind_required", "按计划或明细查询时须指定计划类型", path="kind")
    if kind == "stocking" and order_no is not None:
        raise DomainError("stocking_order_not_applicable", "备料计划没有客户订单", path="order_no")
    if due_from is not None and due_to is not None and due_from > due_to:
        raise DomainError("invalid_date_range", "开始日期不能晚于结束日期", path="due_from")
    labels = material_labels_projection()
    query = task_plan_statement(OperationTask, labels.c.product_name, labels.c.item_name).join(labels, and_(
        labels.c.product_code == OperationTask.product_code, labels.c.version == OperationTask.version,
        labels.c.item_code == OperationTask.item_code,
    ))
    query = filter_task_scope(query, scope=scope, allowed_nodes=permitted_nodes(session, scope))
    for column, value in (
        (OperationTask.plan_type, kind), (OperationTask.plan_id, item_id),
        (func.coalesce(ProductionPlan.no, StockingPlan.no), plan_no), (ProductionPlan.order_no, order_no),
        (OperationTask.operation_node_code, operation_node_code),
        (func.coalesce(ProductionPlan.status, StockingPlan.status), status),
    ):
        if value is not None:
            query = query.where(column == value)
    if keyword:
        query = query.where(or_(*(column.icontains(keyword, autoescape=True) for column in (
            labels.c.product_code, labels.c.product_name, labels.c.item_code, labels.c.item_name,
            func.coalesce(ProductionPlan.no, StockingPlan.no), ProductionPlan.order_no,
        ))))
    if due_from is not None:
        query = query.where(OperationTask.due_date >= due_from)
    if due_to is not None:
        query = query.where(OperationTask.due_date <= due_to)
    query, total = numbered_query(
        session, query, (OperationTask.id,), page_number, limit, descending=False, has_cursor=bool(after_id),
    )
    rows = list(session.execute(query.where(OperationTask.id > after_id).order_by(OperationTask.id).limit(limit + 1)))
    page = rows[:limit]
    ids = {row[0].id for row in page}
    set_ids = {row[0].process_set_id for row in page if row[0].process_set_id is not None}
    process_sets = _task_process_sets(session, set_ids, scope)
    metrics, flows = task_metrics(session, ids), task_flow_quantities(session, ids)
    routed_nodes = processing_node_scopes(session, scope) if page else {}
    inputs = stamp_input_totals(session, {row[0].id for row in page if row[0].department_code == "stamp"})
    neighbors = task_neighbors(session, ids)
    outputs = stamp_output_totals(session, set(inputs))
    return {"data": [{
        **task_snapshot(task), **neighbors[task.id], "plan_type": task.plan_type, "plan_id": task.plan_id,
        "plan_no": number, "order_no": order, "product_code": task.product_code,
        "product_name": product_name, "item_name": item_name, "version": task.version, "edition": task.edition,
        "route_id": task.route_id, "status": state, "plan_revision": revision, "frozen": frozen,
        "supports_process_set": task.operation_node_code in routed_nodes,
        "process_set": process_sets.get(task.process_set_id),
        "stamp_input_quantity": inputs.get(task.id), "stamp_output_quantity": outputs.get(task.id, 0),
        "metrics": metrics[task.id], "material_flows": flows.get(task.id, []),
    } for task, product_name, item_name, number, order, state, revision, frozen in page],
        "total": total, "next_after_id": page[-1][0].id if len(rows) > limit else None}
