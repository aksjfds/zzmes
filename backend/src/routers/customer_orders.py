from typing import Annotated
from uuid import UUID, uuid4

from application import customer_orders_rebuilt
from authorization import require_any_permission
from domain import permissions as p
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Depends, Header, Query, status
from schemas.customer_orders import (
    OrderDraftUpdate,
    OrderRevision,
    RebuiltOrderCreate,
    RebuiltOrderEnvelope,
    RebuiltOrderFilters,
    RebuiltOrderListEnvelope,
)

rebuilt_router = APIRouter(prefix='/customer-orders', tags=['customer-orders'])
Reader = Annotated[dict, Depends(require_any_permission('order:view'))]
Writer = Annotated[dict, Depends(require_any_permission('order:add', csrf=True))]
Editor = Annotated[dict, Depends(require_any_permission(p.ORDER_EDIT, csrf=True))]
Publisher = Annotated[dict, Depends(require_any_permission(p.ORDER_PUBLISH, csrf=True))]
Canceller = Annotated[dict, Depends(require_any_permission(p.ORDER_CANCEL, csrf=True))]
Closer = Annotated[dict, Depends(require_any_permission(p.ORDER_CLOSE, csrf=True))]


@rebuilt_router.get('', response_model=RebuiltOrderListEnvelope)
def rebuilt_orders(filters: Annotated[RebuiltOrderFilters, Depends()], *, _user: Reader):
    rows, total = customer_orders_rebuilt.list_orders(filters)
    return {'data': rows, 'total': total}


@rebuilt_router.post('', response_model=RebuiltOrderEnvelope, status_code=status.HTTP_201_CREATED)
def rebuilt_order_create(payload: RebuiltOrderCreate, *, user: Writer,
                         request_id: Annotated[UUID | None, Header(alias='Idempotency-Key')] = None):
    actor = OperationActor(user['id'], user['role'], None, frozenset(user['permissions']), position=user['position'])
    return customer_orders_rebuilt.create_order(payload, actor=actor, request_id=request_id or uuid4())


@rebuilt_router.get('/detail', response_model=RebuiltOrderEnvelope)
def rebuilt_order_detail(order_no: Annotated[str, Query(min_length=1, max_length=200)], *, _user: Reader):
    return {'data': customer_orders_rebuilt.get_order(order_no.strip())}


@rebuilt_router.put('', response_model=RebuiltOrderEnvelope)
def update_order(payload: OrderDraftUpdate, *, _user: Editor):
    return {'data': customer_orders_rebuilt.save_order(payload)}


OrderNumber = Annotated[str, Query(min_length=1, max_length=200)]


@rebuilt_router.post('/publish', response_model=RebuiltOrderEnvelope)
def publish_order(order_no: OrderNumber, payload: OrderRevision, *, user: Publisher):
    return {'data': customer_orders_rebuilt.change_status(order_no.strip(), 'publish', payload, user['id'])}


@rebuilt_router.post('/cancel', response_model=RebuiltOrderEnvelope)
def cancel_order(order_no: OrderNumber, payload: OrderRevision, *, user: Canceller):
    return {'data': customer_orders_rebuilt.change_status(order_no.strip(), 'cancel', payload, user['id'])}


@rebuilt_router.post('/close', response_model=RebuiltOrderEnvelope)
def close_order(order_no: OrderNumber, payload: OrderRevision, *, user: Closer):
    return {'data': customer_orders_rebuilt.change_status(order_no.strip(), 'close', payload, user['id'])}
