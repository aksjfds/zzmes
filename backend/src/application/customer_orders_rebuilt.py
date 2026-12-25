"""Compose rebuilt customer orders, the customer directory and fulfillment totals."""

from application.rebuilt_operations import execute_operation
from modules.customer_orders.api import (
    change_order_status,
    update_draft,
    create_rebuilt_order,
    get_rebuilt_order,
    list_rebuilt_orders,
)
from modules.errors import DomainError
from modules.sales.rebuilt_customer_api import (
    customer_codes_matching,
    customer_names_by_codes,
    missing_customer_codes,
)
from schemas.customer_orders import OrderDraftUpdate, OrderRevision, RebuiltOrderCreate, RebuiltOrderEnvelope, RebuiltOrderFilters

from database import SessionLocal


def _include_customer_and_delivery(session, orders):
    names = customer_names_by_codes(session, {order['customer_code'] for order in orders})
    for order in orders:
        order['customer_name'] = names[order['customer_code']]
    return orders


def list_orders(filters: RebuiltOrderFilters):
    with SessionLocal() as session:
        matching = customer_codes_matching(session, filters.term) if filters.term else set()
        orders, total = list_rebuilt_orders(session, filters, matching)
        return _include_customer_and_delivery(session, orders), total


def get_order(order_no: str):
    with SessionLocal() as session:
        order = get_rebuilt_order(session, order_no)
        return _include_customer_and_delivery(session, [order])[0]


def create_order(payload: RebuiltOrderCreate, *, actor, request_id):
    def perform(session, journal):
        if missing_customer_codes(session, {payload.customer_code}):
            raise DomainError('customer_not_found', '所选客户不存在，请重新选择', path='customer_code')
        order = create_rebuilt_order(session, payload, actor_user_id=actor.actor_id)
        journal.record('customer_order', order['no'])
        return {'data': _include_customer_and_delivery(session, [order])[0]}

    return execute_operation(request_id, actor, 'order_create', payload, RebuiltOrderEnvelope, perform)


def save_order(payload: OrderDraftUpdate):
    with SessionLocal.begin() as session:
        if missing_customer_codes(session, {payload.customer_code}):
            raise DomainError('customer_not_found', '所选客户不存在，请重新选择', path='customer_code')
        order = update_draft(session, payload)
        return _include_customer_and_delivery(session, [order])[0]


def change_status(order_no: str, action: str, payload: OrderRevision, actor_user_id: int):
    with SessionLocal.begin() as session:
        order = change_order_status(
            session, order_no, action, expected_revision=payload.expected_revision, actor_user_id=actor_user_id,
        )
        return _include_customer_and_delivery(session, [order])[0]
