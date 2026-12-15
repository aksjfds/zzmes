from typing import Annotated, Literal
from uuid import UUID

from application import materials_rebuilt as materials
from authorization import CsrfUser, CurrentUser, production_scope
from domain import permissions as p
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Header, Query, status
from schemas.rebuilt_materials import (
    BinListEnvelope,
    CreateMaterialRequestInput,
    HandoffActionInput,
    HandoffEnvelope,
    HandoffKind,
    HandoffListEnvelope,
    HandoffStatus,
    InboundHandoffInput,
    InboundOptions,
    InternalHandoffInput,
    MaterialOperationEnvelope,
    MaterialRequestEnvelope,
    MaterialRequestListEnvelope,
    MaterialSourceList,
    OutboundHandoffInput,
    StockListEnvelope,
    TransferOptions,
)

rebuilt_router = APIRouter(tags=["material-handoffs"])
OperationKey = Annotated[UUID, Header(alias="Idempotency-Key")]
DocumentNo = Annotated[str, Query(min_length=1, max_length=200)]
RowId = Annotated[int, Query(gt=0, le=9_223_372_036_854_775_807)]
AfterId = Annotated[int, Query(ge=0, le=9_223_372_036_854_775_807)]
Limit = Annotated[int, Query(ge=1, le=200)]


def _actor(user, *permissions):
    if permissions:
        p.require_grant(user["permissions"], *permissions)
    return OperationActor(user["id"], user["role"], production_scope(user), frozenset(user["permissions"]),
                          position=user["position"], worker_code=user["worker_code"])


@rebuilt_router.get("/warehouse-stock", response_model=StockListEnvelope)
def warehouse_stock(*, user: CurrentUser, warehouse_code: str | None = Query(None, min_length=1, max_length=100),
                    after_id: AfterId = 0, limit: Limit = 100):
    return materials.list_stock(_actor(user, p.STOCK_VIEW), warehouse_code=warehouse_code, after_id=after_id, limit=limit)


@rebuilt_router.get("/warehouse-stock/bins", response_model=BinListEnvelope)
def warehouse_bins(*, user: CurrentUser):
    return materials.list_bins(_actor(user))


@rebuilt_router.get("/warehouse-stock/sources", response_model=MaterialSourceList)
def warehouse_sources(stock_in_warehouse_id: RowId, *, user: CurrentUser,
                      task_id: int | None = Query(None, gt=0, le=9_223_372_036_854_775_807),
                      after_id: AfterId = 0, limit: Limit = 100):
    return materials.source_options(stock_in_warehouse_id, actor=_actor(user), task_id=task_id, after_id=after_id, limit=limit)


@rebuilt_router.get("/material-requests/stock-options", response_model=StockListEnvelope)
def stock_options(task_id: RowId, *, user: CurrentUser, warehouse_code: str | None = Query(None, min_length=1, max_length=100),
                  after_id: AfterId = 0, limit: Limit = 100):
    return materials.request_stock(task_id, actor=_actor(user, p.REQUEST_VIEW), warehouse_code=warehouse_code,
                                   after_id=after_id, limit=limit)


@rebuilt_router.get("/material-requests", response_model=MaterialRequestListEnvelope)
def requests(*, user: CurrentUser, before_no: str | None = Query(None, min_length=1, max_length=200),
             limit: Limit = 50, pending_only: bool = False):
    return materials.list_requests(_actor(user, p.REQUEST_VIEW, p.REQUEST_TICKET),
                                    before_no=before_no, limit=limit, pending_only=pending_only)


@rebuilt_router.get("/material-requests/detail", response_model=MaterialRequestEnvelope)
def request_detail(request_no: DocumentNo, *, user: CurrentUser):
    return materials.get_request(request_no, actor=_actor(user, p.REQUEST_VIEW, p.REQUEST_TICKET))


@rebuilt_router.post("/material-requests", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def request_stock(payload: CreateMaterialRequestInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.create_request(payload, actor=_actor(user, p.REQUEST_CREATE), request_id=request_id)


@rebuilt_router.get("/material-handoffs", response_model=HandoffListEnvelope)
def handoffs(*, user: CurrentUser, before_no: str | None = Query(None, min_length=1, max_length=200),
             limit: Limit = 50, state: HandoffStatus | None = None, kind: HandoffKind | None = None):
    return materials.list_handoffs(_actor(user, p.HANDOFF_VIEW, p.HISTORY_VIEW), before_no=before_no,
                                    limit=limit, state=state, kind=kind)


@rebuilt_router.get("/material-handoffs/detail", response_model=HandoffEnvelope)
def handoff_detail(handoff_no: DocumentNo, *, user: CurrentUser):
    return materials.get_handoff(handoff_no, actor=_actor(user, p.HANDOFF_VIEW, p.HISTORY_VIEW))


@rebuilt_router.get("/material-handoffs/inbound-options", response_model=InboundOptions)
def inbound_options(result_no: DocumentNo, *, user: CurrentUser, result_type: Literal["passed", "scrap"] = "passed"):
    return materials.result_destinations(result_no, result_type, actor=_actor(user, p.QC_GOOD, p.QC_SCRAP, p.HANDOFF_CREATE))


@rebuilt_router.get("/material-handoffs/internal-options", response_model=TransferOptions)
def internal_options(result_no: DocumentNo, *, user: CurrentUser):
    return materials.result_destinations(result_no, "internal", actor=_actor(user, p.HANDOFF_CREATE))


@rebuilt_router.post("/material-handoffs/inbound", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def inbound(payload: InboundHandoffInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.create_inbound(payload, actor=_actor(user, p.QC_GOOD, p.QC_SCRAP, p.HANDOFF_CREATE), request_id=request_id)


@rebuilt_router.post("/material-handoffs/outbound", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def outbound(payload: OutboundHandoffInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.create_outbound(payload, actor=_actor(user, p.REQUEST_TICKET), request_id=request_id)


@rebuilt_router.post("/material-handoffs/internal", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def internal(payload: InternalHandoffInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.create_internal(payload, actor=_actor(user, p.HANDOFF_CREATE), request_id=request_id)


@rebuilt_router.post("/material-handoffs/actions", response_model=MaterialOperationEnvelope)
def handoff_action(handoff_no: DocumentNo, payload: HandoffActionInput, *, user: CsrfUser, request_id: OperationKey):
    permission = p.HANDOFF_CONFIRM if payload.action == "issue" else p.HANDOFF_RECEIVE
    return materials.act_handoff(handoff_no, payload, actor=_actor(user, permission), request_id=request_id)
