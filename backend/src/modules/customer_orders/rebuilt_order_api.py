"""Order and item locks for plan and shipment transactions."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import BigInteger, column, select, update, values
from sqlalchemy.orm import Session

from modules.customer_orders.persistence_rebuilt import CustomerOrder, CustomerOrderItem
from modules.errors import DomainError


@dataclass(frozen=True, slots=True)
class OrderReference:
    order_no: str
    customer_code: str
    revision: int
    is_closed: bool


@dataclass(frozen=True, slots=True)
class OrderItemReference:
    id: int
    customer_product_code: str
    quantity: int
    delivered_quantity: int


def lock_order_reference(session: Session, order_no: str) -> OrderReference:
    """Lock the parent row before locking order items or updating a dependent record."""
    order = session.scalar(select(CustomerOrder).where(CustomerOrder.no == order_no).with_for_update(
        read=True,
    ).execution_options(populate_existing=True))
    if order is None:
        raise DomainError("customer_order_missing", "客户订单不存在", status_code=404)
    return OrderReference(order.no, order.customer_code, order.revision, order.closed_at is not None)


def lock_open_order(
    session: Session, order_no: str, *, purpose: Literal['plan', 'shipment'],
) -> OrderReference:
    reference = lock_order_reference(session, order_no)
    if reference.is_closed:
        actions = {'plan': '创建或发布生产计划', 'shipment': '办理销售出库'}
        raise DomainError(
            'customer_order_closed', f'该客户订单已结单，不能{actions[purpose]}', status_code=409
        )
    return reference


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
        CustomerOrder.closed_at,
    ).subquery()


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
