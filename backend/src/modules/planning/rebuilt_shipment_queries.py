"""Cursor reads from actual shipment milestones and warehouse-owned facts."""

from collections import defaultdict

from domain import permissions as p
from domain.material_handoffs import shipment_state
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import (
    SalesShipment,
    SalesShipmentLine,
    StockInWarehouse,
    WarehouseBin,
)


def _scope(actor):
    p.require_grant(actor.permissions, "sales:view", "sales:add", p.STOCK_VIEW, p.WAREHOUSE_SALE_CONFIRM)
    if actor.position == "worker" or actor.actor_role not in {"business", "production", "planner"}:
        raise DomainError("shipment_reader_denied", "无权查看销售出库", status_code=403)
    return shipment_visibility(actor)


def shipment_visibility(actor):
    if actor.position == "worker" or actor.actor_role not in {"business", "production", "planner"}:
        return False
    if actor.actor_role in {"business", "planner"}:
        return True
    return ~select(SalesShipmentLine.id).join(
        StockInWarehouse, StockInWarehouse.id == SalesShipmentLine.stock_in_warehouse_id,
    ).join(WarehouseBin, WarehouseBin.code == StockInWarehouse.warehouse_code).where(
        SalesShipmentLine.shipment_no == SalesShipment.no, WarehouseBin.department_code != actor.department_code,
    ).exists()


def _rows(session, heads):
    lines = defaultdict(list)
    fields = ("id", "line_no", "order_item_id", "product_code", "version", "edition", "stock_in_warehouse_id", "quantity")
    for row in session.scalars(select(SalesShipmentLine).where(
        SalesShipmentLine.shipment_no.in_([head.no for head in heads]),
    ).order_by(SalesShipmentLine.line_no)):
        lines[row.shipment_no].append({field: getattr(row, field) for field in fields})
    return [{**{field: getattr(head, field) for field in (
        "no", "order_no", "customer_code", "sender_name", "created_at", "confirmed_at", "dispatched_at",
    )}, "state": shipment_state(head), "lines": lines[head.no]} for head in heads]


def get_sales_shipment(session, actor, number):
    row = session.scalar(select(SalesShipment).where(SalesShipment.no == number, _scope(actor)))
    if row is None:
        raise DomainError("sales_shipment_missing", "销售出库单不存在或无权查看", status_code=404)
    return {"data": _rows(session, [row])[0]}


def list_sales_shipments(session, actor, *, before_no, limit, order_no=None, state=None):
    query = select(SalesShipment).where(_scope(actor))
    if before_no is not None:
        query = query.where(SalesShipment.no < before_no)
    if order_no is not None:
        query = query.where(SalesShipment.order_no == order_no)
    if state == "pending":
        query = query.where(SalesShipment.confirmed_at.is_(None))
    elif state == "confirmed":
        query = query.where(SalesShipment.confirmed_at.is_not(None), SalesShipment.dispatched_at.is_(None))
    elif state == "dispatched":
        query = query.where(SalesShipment.dispatched_at.is_not(None))
    rows = list(session.scalars(query.order_by(SalesShipment.no.desc()).limit(limit + 1)))
    return {"data": _rows(session, rows[:limit]),
            "next_before_no": rows[limit - 1].no if len(rows) > limit else None}
