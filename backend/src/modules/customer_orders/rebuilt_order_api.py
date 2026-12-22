"""Order and item locks for plan and shipment transactions."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import BigInteger, case, column, func, select, update, values
from sqlalchemy.orm import Session

from modules.customer_orders.persistence_rebuilt import CustomerOrder, CustomerOrderItem
from modules.errors import DomainError


@dataclass(frozen=True, slots=True)
class OrderReference:
    order_no: str
    customer_code: str
    revision: int
    status: str


@dataclass(frozen=True, slots=True)
class OrderItemReference:
    id: int
    customer_product_code: str
    quantity: int
    delivered_quantity: int


def lock_order_reference(session: Session, order_no: str, *, exclusive: bool) -> OrderReference:
    """Lock the parent row before locking order items or updating a dependent record."""
    order = session.scalar(select(CustomerOrder).where(CustomerOrder.no == order_no).with_for_update(
        read=not exclusive,
    ).execution_options(populate_existing=True))
    if order is None:
        raise DomainError("customer_order_missing", "客户订单不存在", status_code=404)
    return OrderReference(order.no, order.customer_code, order.revision, order.status)


def lock_open_order(
    session: Session, order_no: str, *, purpose: Literal['plan', 'shipment'],
) -> OrderReference:
    reference = lock_order_reference(session, order_no, exclusive=purpose == "shipment")
    if reference.status != 'published':
        actions = {'plan': '创建或发布生产计划', 'shipment': '办理销售出库'}
        raise DomainError(
            'customer_order_not_published', f'只有已发布的客户订单可以{actions[purpose]}', status_code=409
        )
    return reference


def shipment_item_codes(session: Session, order_no: str, item_id: int) -> tuple[str, str]:
    row = session.execute(select(CustomerOrder.customer_code, CustomerOrderItem.customer_product_code)
        .join(CustomerOrderItem, CustomerOrderItem.order_no == CustomerOrder.no)
        .where(CustomerOrder.no == order_no, CustomerOrder.status == "published",
               CustomerOrderItem.id == item_id, CustomerOrderItem.quantity > CustomerOrderItem.delivered_quantity)
    ).one_or_none()
    if row is None:
        raise DomainError("shipment_item_unavailable", "订单明细不可出库，请刷新订单", status_code=409)
    return row.customer_code, row.customer_product_code


def lock_order_items(
    session: Session, order_no: str, item_ids: Iterable[int],
) -> dict[int, OrderItemReference]:
    """Lock selected order lines in stable order after the parent has been locked."""
    requested = set(item_ids)
    if not requested:
        return {}
    statement = (
        select(CustomerOrderItem)
        .where(CustomerOrderItem.order_no == order_no, CustomerOrderItem.id.in_(requested))
        .order_by(CustomerOrderItem.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    rows = {
        row.id: OrderItemReference(row.id, row.customer_product_code, row.quantity, row.delivered_quantity)
        for row in session.scalars(statement)
    }
    if requested.difference(rows):
        raise DomainError('order_items_invalid', '所选明细不属于该客户订单', path='items')
    return rows


def order_dates_projection():
    return select(
        CustomerOrder.no.label('order_no'), CustomerOrder.customer_code, CustomerOrder.order_date, CustomerOrder.delivery_date,
        CustomerOrder.closed_at, CustomerOrder.status,
    ).subquery()


def order_statuses(session, numbers):
    if not numbers:
        return {}
    return dict(session.execute(select(CustomerOrder.no, CustomerOrder.status).where(
        CustomerOrder.no.in_(numbers),
    )).all())


def order_line_projection(order_numbers):
    item = CustomerOrderItem
    return select(
        item.id, item.order_no, item.customer_product_code, item.quantity, item.delivered_quantity,
        func.row_number().over(partition_by=item.order_no, order_by=item.id).label("order_line_no"),
    ).where(item.order_no.in_(order_numbers)).subquery()


def order_quantities_projection():
    return select(
        CustomerOrderItem.order_no, CustomerOrderItem.id, CustomerOrderItem.quantity,
    ).subquery()


@dataclass(frozen=True, slots=True)
class DeliveryLocks:
    session: object
    transaction: object
    item_ids: frozenset[int]


def lock_delivery_items(session, item_ids):
    """Acquire all order state and delivery locks at L1, before engineering or stock locks."""
    item_ids = set(item_ids)
    parents = dict(session.execute(select(CustomerOrderItem.id, CustomerOrderItem.order_no).where(
        CustomerOrderItem.id.in_(item_ids),
    )).all())
    if parents.keys() != item_ids:
        raise DomainError("order_items_invalid", "销售订单明细不存在", status_code=409)
    for order_no in sorted(set(parents.values())):
        lock_open_order(session, order_no, purpose="shipment")
    for order_no in sorted(set(parents.values())):
        lock_order_items(session, order_no, [key for key, owner in parents.items() if owner == order_no])
    return DeliveryLocks(session, session.get_transaction(), frozenset(item_ids))


def reverse_deliveries(session, quantities, *, preview):
    """Restore sales-confirmation quantities, including orders completed by that shipment."""
    if not quantities:
        return
    orders = select(CustomerOrder).join(CustomerOrderItem, CustomerOrderItem.order_no == CustomerOrder.no).where(
        CustomerOrderItem.id.in_(quantities),
    ).order_by(CustomerOrder.no)
    items = select(CustomerOrderItem).where(CustomerOrderItem.id.in_(quantities)).order_by(CustomerOrderItem.id)
    if not preview:
        orders = orders.with_for_update(of=CustomerOrder)
        items = items.with_for_update()
    parents = {row.no: row for row in session.scalars(orders.execution_options(populate_existing=True))}
    lines = {row.id: row for row in session.scalars(items.execution_options(populate_existing=True))}
    if any(row.status == "closed" for row in parents.values()):
        raise DomainError("order_closed", "订单已结单，不能撤回出库确认", status_code=409)
    if lines.keys() != quantities.keys() or any(
        line.order_no not in parents or not 0 < quantities[key] <= line.delivered_quantity
        for key, line in lines.items()
    ):
        raise DomainError("delivery_reversal_conflict", "订单交货数量与原流水不一致", status_code=409)
    if preview:
        return
    for line in lines.values():
        line.delivered_quantity -= quantities[line.id]
    for order in parents.values():
        if order.status == "completed":
            order.status = "published"
        order.revision += 1
    session.flush()


def post_locked_deliveries(session, quantities, locked):
    """Maintain the owned projection without taking earlier locks from the posting phase."""
    if not quantities:
        return
    if (not isinstance(locked, DeliveryLocks) or locked.session is not session
            or locked.transaction is not session.get_transaction() or not quantities.keys() <= locked.item_ids):
        raise DomainError("shipment_order_locks_required", "销售记账前必须在同一事务锁定订单明细", status_code=409)
    if any(type(value) is not int or value <= 0 or value > 9_007_199_254_740_991 for value in quantities.values()):
        raise DomainError("shipment_quantity_invalid", "销售数量必须为允许范围内的正整数")
    batch = values(column("item_id", BigInteger), column("quantity", BigInteger)).data(
        sorted(quantities.items()),
    ).cte("delivery_increments")
    changed = set(session.scalars(update(CustomerOrderItem).where(
        CustomerOrderItem.id == batch.c.item_id,
        CustomerOrderItem.delivered_quantity <= CustomerOrderItem.quantity - batch.c.quantity,
    ).values(delivered_quantity=CustomerOrderItem.delivered_quantity + batch.c.quantity).returning(
        CustomerOrderItem.id,
    ).execution_options(synchronize_session=False)))
    if changed != quantities.keys():
        raise DomainError("shipment_order_exceeded", "累计销售数量超过客户订单数", status_code=409)

    affected_orders = select(CustomerOrderItem.order_no).where(CustomerOrderItem.id.in_(changed))
    outstanding = select(CustomerOrderItem.id).where(
        CustomerOrderItem.order_no == CustomerOrder.no,
        CustomerOrderItem.delivered_quantity < CustomerOrderItem.quantity,
    ).correlate(CustomerOrder).exists()
    session.execute(update(CustomerOrder).where(
        CustomerOrder.no.in_(affected_orders), CustomerOrder.status == "published",
    ).values(
        status=case((outstanding, "published"), else_="completed"),
        revision=CustomerOrder.revision + 1,
    ).execution_options(synchronize_session=False))
