from typing import Annotated, Literal
from uuid import UUID

from application import operations_rebuilt as operations
from authorization import CsrfUser, CurrentUser, production_scope
from domain import permissions as p
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Header, Query
from schemas.rebuilt_operations import (
    MaterialTraceEnvelope,
    OperationEnvelope,
    OperationTraceEnvelope,
    LedgerKind,
    ReversalInput,
    ReversalPreview,
    ReversalResult,
)

rebuilt_router = APIRouter(tags=["operation-ledger"])
BusinessNo = Annotated[str, Query(min_length=1, max_length=200)]
RowId = Annotated[int, Query(gt=0, le=9_223_372_036_854_775_807)]


def _actor(user):
    return OperationActor(user["id"], user["role"], production_scope(user), frozenset(user["permissions"]),
                          position=user["position"])


@rebuilt_router.get("/operations/reversal", response_model=ReversalPreview)
def preview(ledger_no: BusinessNo, *, user: CurrentUser):
    p.require_grant(user["permissions"], p.LEDGER_REVERSE, p.LEDGER_REVERSE_OTHERS)
    return operations.preview_reversal(ledger_no, actor=_actor(user))


@rebuilt_router.post("/operations/reversal", response_model=ReversalResult)
def reverse(ledger_no: BusinessNo, payload: ReversalInput, *, user: CsrfUser,
            request_id: Annotated[UUID, Header(alias="Idempotency-Key")]):
    p.require_grant(user["permissions"], p.LEDGER_REVERSE, p.LEDGER_REVERSE_OTHERS)
    return operations.reverse_operation(ledger_no, payload, actor=_actor(user), request_id=request_id)


@rebuilt_router.get("/operations/detail", response_model=OperationEnvelope)
def detail(ledger_no: BusinessNo, *, user: CurrentUser, after_line_no: int = Query(0, ge=0),
           limit: int = Query(100, ge=1, le=200)):
    return operations.read_operation(ledger_no, actor=_actor(user), after_line_no=after_line_no, limit=limit)


@rebuilt_router.get("/operations/trace", response_model=OperationTraceEnvelope)
def audit(record_kind: LedgerKind, record_no: BusinessNo, *, user: CurrentUser,
          cursor: str | None = Query(None, min_length=1, max_length=4096),
          limit: int = Query(50, ge=1, le=200)):
    return operations.operation_trace(record_kind, record_no, actor=_actor(user), cursor=cursor, limit=limit)


@rebuilt_router.get("/operations/material-trace", response_model=MaterialTraceEnvelope)
def trace(ledger_line_id: RowId, *, user: CurrentUser, direction: Literal["sources", "consumers"] = "sources",
          after_edge_id: int = Query(0, ge=0, le=9_223_372_036_854_775_807), limit: int = Query(100, ge=1, le=200)):
    return operations.material_trace(ledger_line_id, actor=_actor(user), direction=direction,
                                      after_edge_id=after_edge_id, limit=limit)
