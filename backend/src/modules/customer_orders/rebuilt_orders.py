from domain.time import business_iso, utc_now
from query_filters import time_ordering
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from modules.customer_orders.persistence_rebuilt import CustomerOrder, CustomerOrderItem
from modules.errors import DomainError


def require_order(session: Session, order_no: str, *, lock: bool = False) -> CustomerOrder:
    statement = select(CustomerOrder).where(CustomerOrder.no == order_no)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    order = session.scalar(statement)
    if order is None:
        raise DomainError('customer_order_missing', '客户订单不存在', status_code=404)
    return order


def _serialize(session, orders):
    if not orders:
        return []
    items = select(CustomerOrderItem).where(
        CustomerOrderItem.order_no.in_([order.no for order in orders])
    ).order_by(CustomerOrderItem.order_no, CustomerOrderItem.id)
    grouped = {}
    for item in session.scalars(items):
        grouped.setdefault(item.order_no, []).append({
            'id': item.id,
            'customer_product_code': item.customer_product_code,
            'quantity': item.quantity,
            'note': item.note,
            'delivered_quantity': item.delivered_quantity,
        })
    return [{
        'no': order.no,
        'upstream_no': order.upstream_no,
        'customer_code': order.customer_code,
        'order_date': order.order_date,
        'delivery_date': order.delivery_date,
        'note': order.note,
        'created_by': order.created_by,
        'created_at': business_iso(order.created_at),
        'closed_by': order.closed_by,
        'closed_at': business_iso(order.closed_at),
        'status': order.status,
        'revision': order.revision,
        'items': grouped.get(order.no, []),
    } for order in orders]


def _matching_customer_code(term):
    return CustomerOrder.no.in_(
        select(CustomerOrderItem.order_no).where(
            CustomerOrderItem.customer_product_code.icontains(term, autoescape=True)
        )
    )


def list_orders(session, filters, customer_numbers: set[str]):
    statement = select(CustomerOrder)
    if filters.term:
        statement = statement.where(or_(
            CustomerOrder.no.icontains(filters.term, autoescape=True),
            CustomerOrder.customer_code.in_(customer_numbers),
            _matching_customer_code(filters.term),
        ))
    if filters.customer_product_code.strip():
        statement = statement.where(_matching_customer_code(filters.customer_product_code.strip()))
    if filters.order_no is not None:
        statement = statement.where(CustomerOrder.no == filters.order_no.strip())
    if filters.status is not None:
        statement = statement.where(CustomerOrder.status == filters.status)
    ranges = (
        (CustomerOrder.order_date, filters.order_date_from, filters.order_date_to),
        (CustomerOrder.delivery_date, filters.delivery_date_from, filters.delivery_date_to),
    )
    for column, start, end in ranges:
        if start is not None and end is not None and start > end:
            raise DomainError('invalid_date_range', '开始日期不能晚于结束日期', status_code=422)
        if start is not None:
            statement = statement.where(column >= start)
        if end is not None:
            statement = statement.where(column <= end)

    ordering = time_ordering(
        filters,
        {
            'order_date': CustomerOrder.order_date,
            'delivery_date': CustomerOrder.delivery_date,
            'created_at': CustomerOrder.created_at,
            'closed_at': CustomerOrder.closed_at,
        },
        (CustomerOrder.created_at.desc(), CustomerOrder.no),
    )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) if filters.include_total else None
    rows = session.scalars(
        statement.order_by(*ordering).offset((filters.page - 1) * filters.page_size).limit(filters.page_size)
    ).all()
    return _serialize(session, rows), total


def get_order(session, order_no):
    return _serialize(session, [require_order(session, order_no)])[0]


def create_order(session, payload, *, actor_user_id):
    statement = (
        insert(CustomerOrder).values(
            **payload.model_dump(exclude={'items'}), created_by=actor_user_id,
        )
        .on_conflict_do_nothing(index_elements=[CustomerOrder.no])
        .returning(CustomerOrder)
    )
    order = session.scalar(statement)
    if order is None:
        raise DomainError('order_no_exists', '客户单号已存在', status_code=409, path='order_no')
    return _save_items(session, order, payload.items)


def _save_items(session, order, items):
    session.add_all(CustomerOrderItem(order_no=order.no, **item.model_dump()) for item in items)
    session.flush()
    return _serialize(session, [order])[0]


def _lock_current(session, number, expected_revision):
    order = require_order(session, number, lock=True)
    if order.revision != expected_revision:
        raise DomainError('customer_order_changed', '订单已变化，请刷新后重试', status_code=409)
    return order


def update_draft(session, payload):
    order = _lock_current(session, payload.no, payload.expected_revision)
    if order.status != 'draft':
        raise DomainError('customer_order_not_draft', '只有草稿订单可以编辑', status_code=409)
    order.customer_code = payload.customer_code
    order.order_date = payload.order_date
    order.delivery_date = payload.delivery_date
    if 'upstream_no' in payload.model_fields_set:
        order.upstream_no = payload.upstream_no
    order.note = payload.note
    order.revision += 1
    session.execute(delete(CustomerOrderItem).where(CustomerOrderItem.order_no == order.no))
    return _save_items(session, order, payload.items)


_TRANSITIONS = {
    'publish': ({'draft'}, 'published'),
    'cancel': ({'draft', 'published'}, 'cancelled'),
    'close': ({'published', 'completed'}, 'closed'),
}


def change_order_status(session, order_no, action, *, expected_revision, actor_user_id):
    order = _lock_current(session, order_no, expected_revision)
    allowed, target = _TRANSITIONS[action]
    if order.status not in allowed:
        raise DomainError('customer_order_transition_invalid', '当前订单状态不允许该操作', status_code=409)
    order.status = target
    if target == 'closed':
        order.closed_at = utc_now()
        order.closed_by = actor_user_id
    order.revision += 1
    session.flush()
    return _serialize(session, [order])[0]
