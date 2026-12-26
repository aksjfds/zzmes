"""订单以订单行、计划以明细、部门以任务为统计单位。"""

from sqlalchemy import and_, case, func, literal, select
from sqlalchemy.dialects.postgresql import aggregate_order_by

from domain.permissions import require_report
from domain.production_operations import DEPARTMENT_NAMES
from modules.customer_orders.order_api import order_dates_projection, order_line_projection
from modules.engineering.node_api import operation_nodes
from modules.engineering.planning_api import material_labels_projection
from modules.planning.execution.persistence import OperationTask
from modules.planning.plans.persistence import ProductionPlan, ProductionPlanItem, StockingPlan, StockingPlanItem
from modules.planning.plans.queries import completion_statement, task_plan_statement
from modules.planning.plans.progress_facts import task_completion_statement
from modules.planning.reports.data import Column, ReportData, number, plan_scope
from modules.sales.customer_api import customer_names_projection

ACTIVE = ("published", "completed")
FACTORY = Column("factory", "厂编", width=30)
MATERIAL = Column("material", "物料", width=26)
PLANNED = number("planned", "计划数")
STORED = number("stored", "已入库")


def _factory(source, labels):
    return func.concat(source.product_code, "-", source.finishing_code, source.version, "\n", labels.product_name)


def _match(source, labels, item):
    return and_(source.product_code == labels.product_code, source.finishing_code == labels.finishing_code, item == labels.item_code)


def _order_plans(filters, *, progress):
    # 同一订单行可有多个计划、版本和补料单。先收敛为一行，再挂接订单数与发货数。
    head, item = ProductionPlan, ProductionPlanItem
    labels = material_labels_projection()
    source = select(
        item.id, item.order_item_id, item.quantity, head.source_plan_no,
        _factory(item, labels.c).label("factory"),
    ).join_from(item, head, head.no == item.plan_no).join(
        labels, _match(item, labels.c, item.product_code),
    ).where(head.status.in_(ACTIVE))
    if progress:
        source = plan_scope(source, literal("production"), head.no, filters.plans)
    source = source.cte()
    products = func.string_agg(source.c.factory.distinct(), aggregate_order_by(literal("\n"), source.c.factory))
    grouped = select(source.c.order_item_id, products.label("factory")).group_by(source.c.order_item_id)
    if progress:
        receipts = completion_statement("production", select(source.c.id)).subquery()
        grouped = grouped.outerjoin(receipts, receipts.c.plan_id == source.c.id).add_columns(
            func.sum(source.c.quantity).filter(source.c.source_plan_no.is_(None)).label("planned"),
            func.sum(receipts.c.completed_quantity).label("stored"),
        )
    return grouped.subquery()


def _orders(filters, *, progress):
    orders = order_dates_projection()
    items = order_line_projection(select(orders.c.order_no))
    customer = customer_names_projection()
    plans = _order_plans(filters, progress=progress)
    query = select(
        items.c.id, orders.c.delivery_date, customer.c.name.label("customer"), orders.c.order_no,
        items.c.customer_product_code, plans.c.factory, items.c.quantity, items.c.delivered_quantity,
        (items.c.quantity - items.c.delivered_quantity).label("remaining"),
    ).join_from(items, orders, orders.c.order_no == items.c.order_no).join(
        customer, customer.c.code == orders.c.customer_code,
    ).join(plans, plans.c.order_item_id == items.c.id, isouter=not (progress and filters.plans)).where(
        orders.c.status.in_(("published", "completed", "closed")),
    )
    columns = (Column("delivery_date", "交货日期"), Column("customer", "客户"), Column("order_no", "客户单号"))
    if not progress:
        columns += (Column("customer_product_code", "客编"),)
    columns += (FACTORY, number("quantity", "订单数"))
    if progress:
        columns += (PLANNED, STORED)
        query = query.add_columns(func.coalesce(plans.c.planned, 0).label("planned"),
                                  func.coalesce(plans.c.stored, 0).label("stored"))
    columns += (number("delivered_quantity", "已发货"), number("remaining", "未交"))
    return ReportData("客户订单进度表" if progress else "客户订单表", columns, query, ("id",))


def _completion(tasks):
    # 与任务列表一致，采购实收优先于品质和加工结果。
    facts = task_completion_statement(select(tasks.c.id)).subquery()
    return select(facts.c.task_id, facts.c.done).distinct(facts.c.task_id).order_by(
        facts.c.task_id, facts.c.priority.desc(),
    ).subquery()


def _department(session, filters):
    source = task_plan_statement(*OperationTask.__table__.c)
    if filters.department_code:
        source = source.where(OperationTask.department_code == filters.department_code)
    if filters.operation_node_code:
        source = source.where(OperationTask.operation_node_code == filters.operation_node_code)
    selected = source.subquery()
    tasks = plan_scope(select(selected), selected.c.plan_type, selected.c.plan_no, filters.plans).cte()
    done = _completion(tasks)
    quantity = func.coalesce(done.c.done, 0)
    labels = material_labels_projection()
    names = {code: node["name"] for code, node in operation_nodes(session).items()}
    query = select(
        tasks.c.id, tasks.c.due_date, tasks.c.plan_no, tasks.c.task_quantity, quantity.label("done"),
        func.greatest(tasks.c.task_quantity - quantity, 0).label("remaining"),
        case(DEPARTMENT_NAMES, value=tasks.c.department_code).label("department"),
        case(names, value=tasks.c.operation_node_code).label("operation"),
        _factory(tasks.c, labels.c).label("factory"), func.concat(tasks.c.item_code, " · ", labels.c.item_name).label("material"),
    ).join_from(tasks, labels, _match(tasks.c, labels.c, tasks.c.item_code)).outerjoin(done, done.c.task_id == tasks.c.id)
    columns = (Column("due_date", "交料日期"), Column("department", "部门"), Column("operation", "工序"),
               Column("plan_no", "计划号"), FACTORY, MATERIAL, number("task_quantity", "任务数"),
               number("done", "完成数"), number("remaining", "未完成"))
    return ReportData("部门生产进度表", columns, query, ("id",))


def _plans(filters, kind):
    production = kind == "production"
    head, item = (ProductionPlan, ProductionPlanItem) if production else (StockingPlan, StockingPlanItem)
    source = select(item).join_from(
        item, head, head.no == item.plan_no,
    ).where(head.status.in_(ACTIVE))
    if production:
        source = source.add_columns(head.source_plan_no)
    items = plan_scope(source, literal(kind), head.no, filters.plans).cte()
    tasks = select(OperationTask.id, OperationTask.plan_id, OperationTask.due_date, OperationTask.task_quantity,
                   OperationTask.operation_node_code, OperationTask.department_code, items.c.quantity).join_from(
        OperationTask, items, items.c.id == OperationTask.plan_id,
    ).where(OperationTask.plan_type == kind).cte()
    done = _completion(tasks)
    # 同一计划的串行工序和多配件任务不能相加。按 BOM 用量折算为计划单位，取可齐套数。
    completed = func.floor(func.coalesce(done.c.done, 0) * tasks.c.quantity / func.nullif(tasks.c.task_quantity, 0))
    stages = [("stamp", "冲压", tasks.c.operation_node_code == "OP-ST")]
    if production:
        stages.extend((("machining", "机加", tasks.c.department_code == "machining"),
                       ("grinding", "打磨", tasks.c.operation_node_code == "OP-GRINDING"),
                       ("assembly", "装配", tasks.c.operation_node_code == "OP-ASSEMBLY")))
    else:
        stages.append(("iqc", "IQC", tasks.c.operation_node_code == "OP-QC-IQC"))
    progress = select(
        tasks.c.plan_id, func.max(tasks.c.due_date).label("due_date"),
        *(func.min(completed).filter(condition).label(key) for key, _, condition in stages),
    ).join_from(tasks, done, done.c.task_id == tasks.c.id, isouter=True).group_by(tasks.c.plan_id).subquery()
    receipts = completion_statement(kind, select(items.c.id)).subquery()
    labels = material_labels_projection()
    code = items.c.product_code if production else func.coalesce(items.c.part_code, items.c.product_code)
    query = select(
        items.c.id, items.c.plan_no, _factory(items.c, labels.c).label("factory"), items.c.quantity.label("planned"),
        *(progress.c[key] for key, _, _ in stages), func.coalesce(receipts.c.completed_quantity, 0).label("stored"),
    ).join_from(items, labels, _match(items.c, labels.c, code)).outerjoin(
        progress, progress.c.plan_id == items.c.id,
    ).outerjoin(receipts, receipts.c.plan_id == items.c.id)
    if production:
        orders = order_dates_projection()
        query = query.join(orders, orders.c.order_no == items.c.order_no).add_columns(orders.c.delivery_date, items.c.source_plan_no)
        columns = (Column("delivery_date", "交货日期"), Column("plan_no", "计划号"), Column("source_plan_no", "来源计划"), FACTORY)
    else:
        query = query.add_columns(progress.c.due_date, func.concat(code, " · ", labels.c.item_name).label("material"))
        columns = (Column("due_date", "交料日期"), Column("plan_no", "计划号"), FACTORY, MATERIAL)
    columns += (PLANNED, *(number(key, title) for key, title, _ in stages), STORED)
    return ReportData("生产计划进度表" if production else "备料计划进度表", columns, query, ("id",))


def plan_dataset(session, actor, department, filters, *, export=False):
    require_report(actor, department, filters.report_type, export)
    kind = filters.report_type
    if kind in {"orders", "orders_progress"}:
        return _orders(filters, progress=kind == "orders_progress")
    if kind == "department":
        return _department(session, filters)
    if kind in {"production", "stocking"}:
        return _plans(filters, kind)
    raise ValueError("Unsupported planning report")
