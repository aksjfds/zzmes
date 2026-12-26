"""PMC reports from plan items and actual-node task facts, with page-local enrichment."""

from domain import permissions as p
from domain.production_operations import DEPARTMENT_NAMES
from sqlalchemy import and_, func, literal, select, union_all

from modules.customer_orders.order_api import (
    order_dates_projection,
    order_quantities_projection,
)
from modules.engineering.planning_api import material_labels_projection
from modules.errors import DomainError
from modules.planning.execution.persistence import OperationTask
from modules.planning.plans.persistence import ProductionPlanItem
from modules.planning.plans.commands import PLAN_MODELS
from modules.planning.plans.queries import (
    _completion_counts,
    task_plan_statement,
)
from modules.planning.plans.progress_facts import METRICS, task_metrics
from modules.planning.common.read_paging import read_page
from modules.planning.reports.data import (
    Column,
    ReportData,
    material_search,
    number,
    plan_scope,
)
from modules.sales.customer_api import customer_names_by_codes

IDENTITY = (Column("plan_type", "计划类型"), Column("plan_no", "计划号"), Column("order_no", "客户单号"),
            Column("product_code", "厂编"), Column("finishing_code", "表面效果编号"), Column("finishing_name", "表面效果"), Column("version", "版本"),
            Column("item_code", "物料编码"), Column("item_name", "物料名称"))
METRIC_LABELS = ("普通派工目标数", "返修目标数", "加工提交目标数", "送检目标数", "QC实收数", "结果登记目标数",
                 "复检目标数", "累计合格判定数", "累计返修判定数", "累计报废判定数", "遗失数", "本工序合格完成数")


def _scope(actor, *permissions):
    p.require_grant(actor.permissions, *permissions)
    if actor.actor_role != "planner":
        raise DomainError("production_report_denied", "生产进度报表仅限PMC", status_code=403)


def _items():
    queries = []
    for kind, (head, item, _) in PLAN_MODELS.items():
        queries.append(select(
            literal(kind).label("plan_type"), head.no.label("plan_no"), item.id.label("plan_id"),
            (ProductionPlanItem.order_no if kind == "production" else literal(None)).label("order_no"),
            (ProductionPlanItem.order_item_id if kind == "production" else literal(None)).label("order_item_id"),
            item.product_code, item.finishing_code, item.version,
            (item.product_code if kind == "production" else func.coalesce(item.part_code, item.product_code)).label("item_code"),
            item.quantity, head.status,
            (item.frozen if kind == "production" else literal(False)).label("frozen"),
        ).select_from(item).join(head, head.no == item.plan_no).where(head.status.in_(("published", "completed"))))
    return union_all(*queries).subquery()


def _filters(query, source, labels, orders, filters):
    query = plan_scope(query, source.c.plan_type, source.c.plan_no, filters.plans)
    query = material_search(query, (source.c.product_code, labels.c.product_name, source.c.finishing_code, labels.c.finishing_name, source.c.item_code, labels.c.item_name), filters.product)
    if filters.delivery_from:
        query = query.where(orders.c.delivery_date >= filters.delivery_from)
    if filters.delivery_to:
        query = query.where(orders.c.delivery_date <= filters.delivery_to)
    return query


def _enrich_customers(session, rows):
    names = customer_names_by_codes(session, {row["customer_code"] for row in rows if row["customer_code"] is not None})
    for row in rows:
        row["customer_name"] = names[row["customer_code"]] if row["customer_code"] is not None else None


def _summary(filters, identity):
    source, labels, orders, amounts = _items(), material_labels_projection(include_finishing_name=True), order_dates_projection(), order_quantities_projection()
    query = select(source, labels.c.product_name, labels.c.finishing_name, labels.c.item_name, orders.c.customer_code, orders.c.delivery_date,
                   amounts.c.quantity.label("order_quantity")).select_from(source).join(labels, and_(
        labels.c.product_code == source.c.product_code, labels.c.finishing_code == source.c.finishing_code, labels.c.item_code == source.c.item_code,
    )).outerjoin(orders, orders.c.order_no == source.c.order_no).outerjoin(amounts, amounts.c.id == source.c.order_item_id)
    query = _filters(query, source, labels, orders, filters)
    def enrich(session, rows):
        _enrich_customers(session, rows)
        completed = {kind: _completion_counts(session, kind, {row["plan_id"] for row in rows if row["plan_type"] == kind})
                     for kind in ("production", "stocking")}
        for row in rows:
            row["completed_quantity"] = completed[row["plan_type"]].get(row["plan_id"], 0)
    columns = (*identity, Column("customer_name", "客户"), Column("delivery_date", "订单交期"),
               number("order_quantity", "订单数"), number("quantity", "计划数"), number("completed_quantity", "合格实收入库数"))
    return ReportData("生产进度总表", columns, query, ("plan_type", "plan_no", "plan_id"), enrich)


def _department(filters, identity):
    source = task_plan_statement(*OperationTask.__table__.c).subquery()
    labels, orders = material_labels_projection(include_finishing_name=True), order_dates_projection()
    query = select(source, source.c.id.label("task_id"), labels.c.product_name, labels.c.finishing_name, labels.c.item_name,
                   orders.c.customer_code, orders.c.delivery_date).join(labels, and_(
        labels.c.product_code == source.c.product_code, labels.c.finishing_code == source.c.finishing_code, labels.c.item_code == source.c.item_code,
    )).outerjoin(orders, orders.c.order_no == source.c.order_no).where(source.c.department_code == filters.department_code)
    query = _filters(query, source, labels, orders, filters)
    def enrich(session, rows):
        _enrich_customers(session, rows)
        totals = task_metrics(session, {row["task_id"] for row in rows})
        for row in rows:
            row.update(totals[row["task_id"]])
    columns = (*identity, Column("node_code", "节点编码"), Column("operation_node_code", "工序编码"),
               Column("customer_name", "客户"), Column("delivery_date", "订单交期"), Column("due_date", "工序交料日期"),
               number("task_quantity", "工序计划数"), *(number(key, title) for key, title in zip(METRICS, METRIC_LABELS, strict=True)))
    return ReportData(f"{DEPARTMENT_NAMES[filters.department_code]}生产进度", columns, query, ("id",), enrich)


def production_report_dataset(actor, filters, *, export=False):
    _scope(actor, p.PLAN_REPORT if export else p.PLAN_REPORT_VIEW)
    return _dataset(filters, export=export)


def _dataset(filters, *, export):
    identity = IDENTITY if export else (*IDENTITY, Column("product_name", "工程产品名称"), Column("frozen", "已冻结"))
    if filters.report_type == "department":
        if filters.department_code not in DEPARTMENT_NAMES:
            raise DomainError("report_department_invalid", "请选择有效生产部门")
        return _department(filters, identity)
    return _summary(filters, identity)


def production_report_plan_choices(session, actor, filters, *, keyword="", cursor=None, limit=30):
    _scope(actor, p.PLAN_REPORT_VIEW, p.PLAN_REPORT)
    dataset = _dataset(filters, export=False)
    facts = dataset.query.order_by(None).subquery()
    query = select(facts.c.plan_type, facts.c.plan_no).distinct()
    if keyword:
        query = query.where(facts.c.plan_no.icontains(keyword, autoescape=True))
    rows, following = read_page(session, query, ("plan_type", "plan_no"), cursor=cursor, limit=limit)
    return {"data": [{"kind": row["plan_type"], "plan_no": row["plan_no"]} for row in rows], "next_cursor": following}
