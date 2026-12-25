"""Cursor reads from actual shipment milestones and warehouse-owned facts."""

from collections import defaultdict

from domain import permissions as p
from domain.material_moves import shipment_state
from sqlalchemy import or_, select

from modules.customer_orders.rebuilt_order_api import order_line_projection, order_statuses
from modules.errors import DomainError
from modules.planning.rebuilt_read_paging import numbered_query
from modules.planning.rebuilt_warehouse_scope import allowed_bin
from modules.planning.persistence_rebuilt_inventory import (
    SalesShipment,
    SalesShipmentLine,
    StockInWarehouse,
    WarehouseBin,
)


def _scope(actor):
    p.require_grant(actor.permissions, "sales:view", p.SALES_RECORDS)
    if actor.actor_role not in {"business", "production", "planner"}:
        raise DomainError("shipment_reader_denied", "无权查看销售出库", status_code=403)
    return shipment_visibility(actor)


def shipment_visibility(actor):
    if actor.actor_role not in {"business", "production", "planner"}:
        return False
    if actor.actor_role in {"business", "planner"}:
        return True
    return ~select(SalesShipmentLine.id).join(
        StockInWarehouse, StockInWarehouse.id == SalesShipmentLine.stock_in_warehouse_id,
    ).join(WarehouseBin, WarehouseBin.code == StockInWarehouse.warehouse_code).where(
        SalesShipmentLine.shipment_no == SalesShipment.no,
        or_(WarehouseBin.department_code != actor.department_code, ~allowed_bin(actor, WarehouseBin.code)),
    ).exists()


def shipment_line_query(order_numbers):
    items = order_line_projection(order_numbers)
    line = SalesShipmentLine
    return select(
        *line.__table__.c, items.c.order_line_no, items.c.customer_product_code,
        WarehouseBin.name.label("warehouse_name"), StockInWarehouse.warehouse_code,
    ).select_from(line).join(items, items.c.id == line.order_item_id).join(
        StockInWarehouse, StockInWarehouse.id == line.stock_in_warehouse_id,
    ).join(WarehouseBin, WarehouseBin.code == StockInWarehouse.warehouse_code).order_by(line.line_no)


def shipment_rows(session, heads):
    if not heads:
        return []
    order_numbers = {head.order_no for head in heads}
    statuses = order_statuses(session, order_numbers)
    lines = defaultdict(list)
    query = shipment_line_query(order_numbers).where(SalesShipmentLine.shipment_no.in_([head.no for head in heads]))
    fields = ("id", "line_no", "order_item_id", "order_line_no", "customer_product_code", "warehouse_name",
              "product_code", "version", "edition", "stock_in_warehouse_id", "quantity")
    for row in session.execute(query).mappings():
        lines[row["shipment_no"]].append({field: row[field] for field in fields})
    return [{**{field: getattr(head, field) for field in (
        "no", "order_no", "customer_code", "sender_name", "created_at", "confirmed_at", "dispatched_at",
    )}, "order_status": statuses[head.order_no], "state": shipment_state(head), "lines": lines[head.no]} for head in heads]


def require_visible_shipment(session, actor, number):
    row = session.scalar(select(SalesShipment).where(SalesShipment.no == number, _scope(actor)))
    if row is None:
        raise DomainError("sales_shipment_missing", "销售出库单不存在或无权查看", status_code=404)
    return row


def get_sales_shipment(session, actor, number):
    row = require_visible_shipment(session, actor, number)
    return {"data": shipment_rows(session, [row])[0]}


def shipment_query(actor, order_no=None, state=None):
    query = select(SalesShipment).where(_scope(actor))
    if order_no is not None:
        query = query.where(SalesShipment.order_no == order_no)
    if state == "pending":
        query = query.where(SalesShipment.confirmed_at.is_(None))
    elif state == "confirmed":
        query = query.where(SalesShipment.confirmed_at.is_not(None))
    return query


def list_sales_shipments(session, actor, *, page_number=None, before_no, limit, order_no=None, state=None):
    query = shipment_query(actor, order_no, state)
    query, total = numbered_query(session, query, (SalesShipment.no,), page_number, limit, has_cursor=before_no is not None)
    if before_no is not None:
        query = query.where(SalesShipment.no < before_no)
    rows = list(session.scalars(query.order_by(SalesShipment.no.desc()).limit(limit + 1)))
    return {"data": shipment_rows(session, rows[:limit]),
            "total": total, "next_before_no": rows[limit - 1].no if len(rows) > limit else None}
