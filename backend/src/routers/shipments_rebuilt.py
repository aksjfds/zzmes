from typing import Annotated
from uuid import UUID

from application import shipments_rebuilt as shipments
from authorization import CsrfUser, CurrentUser, production_scope
from domain import permissions as p
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Header, Query, status
from schemas.rebuilt_materials import (
    MaterialOperationEnvelope,
    MaterialSourceList,
    StockListEnvelope,
)
from schemas.rebuilt_shipments import (
    ShipmentAction,
    ShipmentCreate,
    ShipmentListEnvelope,
    ShipmentStatus,
)

rebuilt_router = APIRouter(tags=["sales-shipments"])
OperationKey = Annotated[UUID, Header(alias="Idempotency-Key")]
DocumentNo = Annotated[str, Query(min_length=1, max_length=200)]
AfterId = Annotated[int, Query(ge=0, le=9_223_372_036_854_775_807)]
Limit = Annotated[int, Query(ge=1, le=200)]


def _actor(user, *permissions):
    if permissions:
        p.require_grant(user["permissions"], *permissions)
    return OperationActor(user["id"], user["role"], production_scope(user), frozenset(user["permissions"]),
                          position=user["position"])


@rebuilt_router.get("/sales-shipments", response_model=ShipmentListEnvelope)
def list_shipments(*, user: CurrentUser, order_no: str | None = Query(None, min_length=1, max_length=200),
                   state: ShipmentStatus | None = None, before_no: str | None = Query(None, min_length=1, max_length=200),
                   page_number: int | None = Query(None, ge=1, le=100_000_000), limit: Limit = 50):
    return shipments.list_shipments(_actor(user), order_no=order_no, state=state, before_no=before_no, page_number=page_number, limit=limit)


@rebuilt_router.get("/sales-shipments/stock-options", response_model=StockListEnvelope)
def stock_options(*, user: CurrentUser, order_no: str | None = Query(None, min_length=1, max_length=200),
                  product_code: str | None = Query(None, min_length=1, max_length=200),
                  order_item_id: int | None = Query(None, gt=0, le=9_223_372_036_854_775_807),
                  after_id: AfterId = 0, page_number: int | None = Query(None, ge=1, le=100_000_000), limit: Limit = 100):
    return shipments.finished_stock_options(_actor(user), order_no=order_no, order_item_id=order_item_id,
                                            product_code=product_code,
                                            after_id=after_id, page_number=page_number, limit=limit)


@rebuilt_router.get("/sales-shipments/sources", response_model=MaterialSourceList)
def stock_sources(stock_in_warehouse_id: Annotated[int, Query(gt=0, le=9_223_372_036_854_775_807)],
                  *, user: CurrentUser, after_id: AfterId = 0, limit: Limit = 100, summary_only: bool = False):
    return shipments.source_options(stock_in_warehouse_id, actor=_actor(user), after_id=after_id,
                                    limit=limit, summary_only=summary_only)


@rebuilt_router.post("/sales-shipments", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def create_shipment(payload: ShipmentCreate, *, user: CsrfUser, request_id: OperationKey):
    return shipments.create_shipment(payload, request_id=request_id, actor=_actor(user, "sales:add"))


@rebuilt_router.post("/sales-shipments/actions", response_model=MaterialOperationEnvelope)
def act_shipment(shipment_no: DocumentNo, payload: ShipmentAction, *, user: CsrfUser, request_id: OperationKey):
    return shipments.act_shipment(shipment_no, payload, request_id=request_id, actor=_actor(user, p.WAREHOUSE_SALE_CONFIRM))
