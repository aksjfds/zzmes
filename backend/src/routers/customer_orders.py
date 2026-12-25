from typing import Annotated
from uuid import UUID, uuid4

from application import customer_orders as orders
from core.authorization import require_any_permission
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

router = APIRouter(prefix='/customer-orders', tags=['customer-orders'])
Reader = Annotated[dict, Depends(require_any_permission('order:view'))]
Writer = Annotated[dict, Depends(require_any_permission('order:add', csrf=True))]
Editor = Annotated[dict, Depends(require_any_permission(p.ORDER_EDIT, csrf=True))]
Publisher = Annotated[dict, Depends(require_any_permission(p.ORDER_PUBLISH, csrf=True))]
Canceller = Annotated[dict, Depends(require_any_permission(p.ORDER_CANCEL, csrf=True))]
Closer = Annotated[dict, Depends(require_any_permission(p.ORDER_CLOSE, csrf=True))]


@router.get('', response_model=RebuiltOrderListEnvelope)
def rebuilt_orders(filters: Annotated[RebuiltOrderFilters, Depends()], *, _user: Reader):
    rows, total = orders.list_orders(filters)
    return {'data': rows, 'total': total}


@router.post('', response_model=RebuiltOrderEnvelope, status_code=status.HTTP_201_CREATED)
def rebuilt_order_create(payload: RebuiltOrderCreate, *, user: Writer,
                         request_id: Annotated[UUID | None, Header(alias='Idempotency-Key')] = None):
    actor = OperationActor(user['id'], user['role'], None, frozenset(user['permissions']))
    return orders.create_order(payload, actor=actor, request_id=request_id or uuid4())


@router.get('/detail', response_model=RebuiltOrderEnvelope)
def rebuilt_order_detail(order_no: Annotated[str, Query(min_length=1, max_length=200)], *, _user: Reader):
    return {'data': orders.get_order(order_no.strip())}


@router.put('', response_model=RebuiltOrderEnvelope)
def update_order(payload: OrderDraftUpdate, *, _user: Editor):
    return {'data': orders.save_order(payload)}


OrderNumber = Annotated[str, Query(min_length=1, max_length=200)]


@router.post('/publish', response_model=RebuiltOrderEnvelope)
def publish_order(order_no: OrderNumber, payload: OrderRevision, *, user: Publisher):
    return {'data': orders.change_status(order_no.strip(), 'publish', payload, user['id'])}


@router.post('/cancel', response_model=RebuiltOrderEnvelope)
def cancel_order(order_no: OrderNumber, payload: OrderRevision, *, user: Canceller):
    return {'data': orders.change_status(order_no.strip(), 'cancel', payload, user['id'])}


@router.post('/close', response_model=RebuiltOrderEnvelope)
def close_order(order_no: OrderNumber, payload: OrderRevision, *, user: Closer):
    return {'data': orders.change_status(order_no.strip(), 'close', payload, user['id'])}
