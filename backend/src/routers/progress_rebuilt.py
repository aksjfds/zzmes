from typing import Annotated

from application import progress_rebuilt as progress
from authorization import CurrentUser, production_scope
from domain import permissions as p
from domain.errors import DomainViolation
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Query
from schemas.rebuilt_progress import (
    BoardEnvelope,
    BoardFilters,
    CurrentMaterialEnvelope,
    CurrentMaterialFilters,
    OrderProgressEnvelope,
    OrderProgressFilters,
    ProductionProgressEnvelope,
    ProgressFilters,
    StockSummaryEnvelope,
)

rebuilt_router = APIRouter(tags=["production-progress"])


def _actor(user):
    return OperationActor(user["id"], user["role"], production_scope(user), frozenset(user["permissions"]),
                          position=user["position"])


def _global(user, permission):
    p.require_grant(user["permissions"], permission)
    if user["role"] != "planner":
        raise DomainViolation("global_progress_denied", "整体生产进度仅限PMC", status_code=403)


@rebuilt_router.get("/production-progress/board", response_model=BoardEnvelope)
def board(filters: Annotated[BoardFilters, Query()], *, user: CurrentUser):
    _global(user, p.PLAN_PROGRESS)
    return progress.production_board(**filters.model_dump())


@rebuilt_router.get("/production-progress", response_model=ProductionProgressEnvelope)
def production(filters: Annotated[ProgressFilters, Query()], *, user: CurrentUser):
    _global(user, p.PREPARATION_PROGRESS if filters.plan_type == "stocking" else p.PLAN_PROGRESS)
    return progress.production_progress(filters.plan_type, **filters.model_dump(exclude={"plan_type"}))


@rebuilt_router.get("/production-progress/orders", response_model=OrderProgressEnvelope)
def orders(filters: Annotated[OrderProgressFilters, Query()], *, user: CurrentUser):
    _global(user, p.ORDER_PROGRESS)
    return progress.order_progress(**filters.model_dump())


@rebuilt_router.get("/materials/current", response_model=CurrentMaterialEnvelope)
def materials(filters: Annotated[CurrentMaterialFilters, Query()], *, user: CurrentUser):
    return progress.current_materials(_actor(user), **filters.model_dump())


@rebuilt_router.get("/materials/summary", response_model=StockSummaryEnvelope)
def summary(*, user: CurrentUser, cursor: str | None = Query(None, min_length=1, max_length=4096),
            page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200)):
    return progress.stock_summary(_actor(user), cursor=cursor, page_number=page_number, limit=limit)
