"""Warehouse receipt of externally inspected purchased components."""

from collections import defaultdict

from sqlalchemy import and_, func, or_, select

from domain import permissions as p
from domain.material_moves import require_warehouse_purpose, warehouse_purpose
from domain.material_posting import MaterialLine, PostingBatch
from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.persistence_rebuilt_inventory import PurchaseOrder, PurchaseReceipt, WarehouseBin
from modules.planning.rebuilt_material_facts import require_warehouse_access
from modules.planning.rebuilt_warehouse_scope import allowed_bin
from modules.planning.rebuilt_operation_access import require_department_operation
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_purchase_facts import active_purchases
from modules.planning.rebuilt_stock_keys import WarehouseKey
from modules.planning.rebuilt_stock_progress import (
    ProgressSpec, StockIdentity, ensure_stock_identities, reuse_stock_progress,
)


def _open_orders(session, actor, ids):
    lines = active_purchases().c
    remaining = lines.quantity - func.sum(lines.received)
    query = select(lines.task_id, lines.purchase_no, lines.quantity, remaining).where(
        lines.task_id.in_(ids),
    ).group_by(lines.task_id, lines.purchase_no, lines.quantity).having(
        remaining > 0, func.bool_and(allowed_bin(actor, lines.warehouse_code)),
    ).order_by(lines.purchase_no)
    result = defaultdict(list)
    for task, no, quantity, left in session.execute(query):
        result[task].append({"no": no, "quantity": quantity, "remaining": int(left)})
    return result


def purchase_options(session, actor, after_id, limit, keyword=""):
    require_department_operation(actor, "warehouse", p.PURCHASE_RECEIVE)
    task = OperationTask
    labels = material_labels_projection()
    tasks = task_plan_statement(
        task.id, task.product_code, task.version, task.edition, task.item_code, task.task_quantity, labels.c.item_name,
    ).join(labels, and_(
        labels.c.product_code == task.product_code, labels.c.version == task.version, labels.c.item_code == task.item_code,
    )).where(task.operation_node_code == "OP-BUY", task.department_code == "purchase", task.item_kind == "part",
             task.id > after_id).subquery()
    query = select(tasks).where(tasks.c.status == "published")
    if keyword:
        query = query.where(or_(*(field.icontains(keyword, autoescape=True) for field in (
            tasks.c.plan_no, tasks.c.product_code, tasks.c.item_code, tasks.c.item_name,
        ))))
    rows = session.execute(query.order_by(tasks.c.id).limit(limit + 1)).mappings().all()
    orders = _open_orders(session, actor, [row.id for row in rows[:limit]])
    fields = ("id", "plan_no", "frozen", "product_code", "version", "edition", "item_code", "item_name", "task_quantity")
    bins = session.scalars(select(WarehouseBin).where(
        WarehouseBin.department_code == actor.department_code, allowed_bin(actor, WarehouseBin.code),
    ).order_by(WarehouseBin.code))
    return {
        "data": [{**{key: row[key] for key in fields}, "purchases": orders[row.id]} for row in rows[:limit]],
        "next_after_id": rows[limit - 1].id if len(rows) > limit else None,
        "bins": [{"code": row.code, "name": row.name} for row in bins if warehouse_purpose(row.code) == "material"],
    }


def _purchase_number(session, journal, actor, payload):
    if payload.purchase_no:
        orders = _open_orders(session, actor, [payload.task_id])[payload.task_id]
        order = next((row for row in orders if row["no"] == payload.purchase_no), None)
        if not order or order["quantity"] != payload.quantity or payload.received > order["remaining"]:
            raise DomainError("purchase_changed", "采购记录已变化或剩余数量不足，请刷新", status_code=409)
        return payload.purchase_no
    if payload.received > payload.quantity:
        raise DomainError("purchase_exceeded", "接收数量不能超过采购数量")
    number = "PO-" + journal.no
    session.add(PurchaseOrder(no=number, task_id=payload.task_id, quantity=payload.quantity))
    session.flush()
    return number


def receive_purchase(session, journal, actor, payload):
    require_department_operation(actor, "warehouse", p.PURCHASE_RECEIVE)
    require_warehouse_access(session, actor, payload.warehouse_code, p.PURCHASE_RECEIVE)
    require_warehouse_purpose(payload.warehouse_code, "material")
    task = session.get(OperationTask, payload.task_id)
    if (not task or task.operation_node_code != "OP-BUY" or task.department_code != "purchase"
            or task.item_kind != "part"):
        raise DomainError("purchase_task_invalid", "请选择外购入库工序任务")
    number = _purchase_number(session, journal, actor, payload)
    journal.record("purchase_receipt", journal.no)
    session.add(PurchaseReceipt(
        ledger_no=journal.no, purchase_no=number, warehouse_code=payload.warehouse_code,
        received=payload.received, accepted=payload.accepted, returned=payload.returned, note=payload.note or None,
    ))
    if payload.accepted:
        identity = StockIdentity(task.product_code, task.version, task.edition, task.item_code)
        stock = ensure_stock_identities(session, [identity])[identity]
        spec = ProgressSpec(stock, task.route_id, entry_point_code=task.node_code,
                            entry_node_code=task.node_code, completed_operations=(task.node_code,))
        progress = reuse_stock_progress(session, [spec])[spec]
        balance = WarehouseKey(stock, payload.warehouse_code, progress, "passed")
        journal.post(PostingBatch(materials=(MaterialLine(balance, payload.accepted),)))
    return {"data": {"record_kind": "purchase_receipt", "record_no": journal.no,
                     "quantity": payload.accepted, "state": "confirmed"}}
