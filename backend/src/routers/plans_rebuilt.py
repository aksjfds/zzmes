from datetime import date
from typing import Annotated
from uuid import UUID

from application import plans_rebuilt as plans
from application import tasks_rebuilt as tasks
from authorization import (
    CsrfUser,
    CurrentUser,
    production_scope,
    require_any_permission,
)
from domain import permissions as p
from domain.errors import DomainViolation
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Depends, Header, Query, status
from schemas.rebuilt_plans import (
    OperationTaskListEnvelope,
    OrderPlanLinkEnvelope,
    PlanEnvelope,
    PlanFreezeChange,
    PlanKind,
    PlanListEnvelope,
    PlanStateChange,
    PlanStatus,
    PreparationOptionsEnvelope,
    ProcessSetChoice,
    ProcessSetsEnvelope,
    ProductionPlanCreate,
    ProductionPlanUpdate,
    ProductScheduleChange,
    ScheduleChange,
    ScheduleEnvelope,
    StockingPlanCreate,
    StockingPlanUpdate,
)

rebuilt_router = APIRouter(tags=["production-planning"])

PlanNumber = Annotated[str, Query(min_length=1, max_length=200)]
RowId = Annotated[int, Query(gt=0, le=9_223_372_036_854_775_807)]
OperationKey = Annotated[UUID, Header(alias="Idempotency-Key")]
ScheduleReader = Annotated[dict, Depends(require_any_permission(p.PLAN_SCHEDULE))]

STATE_PERMISSIONS = {
    "publish": p.PLAN_CONFIRM, "withdraw": p.PLAN_UNCONFIRM, "cancel": p.PLAN_CANCEL, "complete": p.PLAN_COMPLETE,
}
PREPARATION_STATE_PERMISSIONS = {
    "publish": p.PREPARATION_CONFIRM, "withdraw": p.PREPARATION_UNCONFIRM,
    "cancel": p.PREPARATION_CANCEL, "complete": p.PREPARATION_COMPLETE,
}


def _actor(user):
    return OperationActor(
        actor_id=user["id"], actor_role=user["role"], scope=production_scope(user),
        permissions=frozenset(user["permissions"]), position=user["position"],
    )


def _require_management_scope(user):
    if user["department_code"] is not None:
        raise DomainViolation("permission_denied", "生产部门账号只能访问本部门工序", status_code=403)


def _plan_reader(permission):
    def reader(user: CurrentUser):
        p.require_grant(user["permissions"], permission)
        _require_management_scope(user)
        return user

    return reader


PlannerReader = Annotated[dict, Depends(_plan_reader(p.PLAN_VIEW))]
StockingReader = Annotated[dict, Depends(_plan_reader(p.PREPARATION_VIEW))]


def _management_actor(user):
    _require_management_scope(user)
    return _actor(user)


def _task_scope(user, department_code):
    scope = production_scope(user)
    if scope is not None:
        p.require_grant(user["permissions"], p.DEPARTMENT_WORK_ORDER_VIEW)
        if department_code is not None and department_code != scope:
            raise DomainViolation("permission_denied", "只能查看本部门授权工序", status_code=403)
        return scope
    p.require_grant(user["permissions"], p.TASK_VIEW)
    return department_code


def _state_change(kind, plan_no, payload, user, request_id):
    permissions = STATE_PERMISSIONS if kind == "production" else PREPARATION_STATE_PERMISSIONS
    p.require_grant(user["permissions"], permissions[payload.action])
    return plans.change_status(kind, plan_no.strip(), payload, request_id=request_id, actor=_management_actor(user))


@rebuilt_router.get("/production-plans", response_model=PlanListEnvelope)
def list_production_plans(
    *, _user: PlannerReader, before_no: str | None = Query(None, min_length=1, max_length=200),
    page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200),
    order_no: str | None = Query(None, min_length=1, max_length=200), state: PlanStatus | None = None,
    keyword: str = Query("", max_length=200),
):
    return plans.list_plans(
        "production", order_no=order_no, status=state, keyword=keyword.strip(), before_no=before_no, page_number=page_number, limit=limit,
    )


@rebuilt_router.post("/production-plans", response_model=PlanEnvelope, status_code=status.HTTP_201_CREATED)
def create_production_plan(payload: ProductionPlanCreate, *, user: CsrfUser, request_id: OperationKey):
    p.require_grant(user["permissions"], p.PLAN_ADD)
    return plans.create_plan("production", payload, request_id=request_id, actor=_management_actor(user))


@rebuilt_router.get("/production-plans/detail", response_model=PlanEnvelope)
def production_plan_detail(plan_no: PlanNumber, *, _user: PlannerReader):
    return plans.get_plan("production", plan_no.strip())


@rebuilt_router.get("/production-plans/order-plan-links", response_model=OrderPlanLinkEnvelope)
def order_plan_links(order_nos: Annotated[list[PlanNumber], Query(min_length=1, max_length=200)], *, user: PlannerReader):
    p.require_grant(user["permissions"], "order:view")
    return plans.list_order_plan_links([number.strip() for number in order_nos])


@rebuilt_router.put("/production-plans/detail", response_model=PlanEnvelope)
def edit_production_plan(plan_no: PlanNumber, payload: ProductionPlanUpdate, *, user: CsrfUser, request_id: OperationKey):
    p.require_grant(user["permissions"], p.PLAN_EDIT)
    return plans.edit_plan("production", plan_no.strip(), payload, request_id=request_id, actor=_management_actor(user))


@rebuilt_router.post("/production-plans/actions", response_model=PlanEnvelope)
def production_plan_action(plan_no: PlanNumber, payload: PlanStateChange, *, user: CsrfUser, request_id: OperationKey):
    return _state_change("production", plan_no, payload, user, request_id)


@rebuilt_router.put("/production-plans/freeze", response_model=PlanEnvelope)
def freeze_plan_item(
    plan_no: PlanNumber, item_id: RowId, payload: PlanFreezeChange, *, user: CsrfUser, request_id: OperationKey,
):
    p.require_grant(user["permissions"], p.PLAN_FREEZE if payload.frozen else p.PLAN_UNFREEZE)
    return plans.set_freeze(plan_no.strip(), item_id, payload, request_id=request_id, actor=_management_actor(user))


@rebuilt_router.get("/stocking-plans", response_model=PlanListEnvelope)
def list_stocking_plans(
    *, _user: StockingReader, before_no: str | None = Query(None, min_length=1, max_length=200),
    page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200),
    state: PlanStatus | None = None, keyword: str = Query("", max_length=200),
):
    return plans.list_plans("stocking", status=state, keyword=keyword.strip(), before_no=before_no, page_number=page_number, limit=limit)


@rebuilt_router.post("/stocking-plans", response_model=PlanEnvelope, status_code=status.HTTP_201_CREATED)
def create_stocking_plan(payload: StockingPlanCreate, *, user: CsrfUser, request_id: OperationKey):
    p.require_grant(user["permissions"], p.PREPARATION_ADD)
    return plans.create_plan("stocking", payload, request_id=request_id, actor=_management_actor(user))


@rebuilt_router.get("/stocking-plans/detail", response_model=PlanEnvelope)
def stocking_plan_detail(plan_no: PlanNumber, *, _user: StockingReader):
    return plans.get_plan("stocking", plan_no.strip())


@rebuilt_router.put("/stocking-plans/detail", response_model=PlanEnvelope)
def edit_stocking_plan(plan_no: PlanNumber, payload: StockingPlanUpdate, *, user: CsrfUser, request_id: OperationKey):
    p.require_grant(user["permissions"], p.PREPARATION_EDIT)
    return plans.edit_plan("stocking", plan_no.strip(), payload, request_id=request_id, actor=_management_actor(user))


@rebuilt_router.post("/stocking-plans/actions", response_model=PlanEnvelope)
def stocking_plan_action(plan_no: PlanNumber, payload: PlanStateChange, *, user: CsrfUser, request_id: OperationKey):
    return _state_change("stocking", plan_no, payload, user, request_id)


@rebuilt_router.get("/stocking-plans/preparation-options", response_model=PreparationOptionsEnvelope)
def list_preparation_options(
    product_code: Annotated[str, Query(min_length=1, max_length=200)],
    version: Annotated[str, Query(min_length=1, max_length=100)],
    edition: Annotated[str, Query(pattern=r"^[0-9]{2,}$", max_length=100)],
    part_code: Annotated[str, Query(min_length=1, max_length=200)],
    *, _user: StockingReader,
):
    return plans.preparation_options((product_code.strip(), version.strip(), edition), part_code.strip())


@rebuilt_router.get("/operation-tasks", response_model=OperationTaskListEnvelope)
def list_operation_tasks(
    *, user: CurrentUser, kind: PlanKind | None = None, plan_no: str | None = Query(None, min_length=1, max_length=200),
    item_id: int | None = Query(None, gt=0, le=9_223_372_036_854_775_807),
    operation_node_code: str | None = Query(None, min_length=1, max_length=100),
    department_code: str | None = Query(None, min_length=1, max_length=50),
    order_no: str | None = Query(None, min_length=1, max_length=200), keyword: str = Query("", max_length=200),
    due_from: date | None = None, due_to: date | None = None, state: PlanStatus | None = None,
    after_id: int = Query(0, ge=0, le=9_223_372_036_854_775_807), page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200),
):
    return tasks.list_tasks(
        kind=kind, plan_no=plan_no, item_id=item_id, operation_node_code=operation_node_code,
        order_no=order_no, keyword=keyword.strip(),
        due_from=due_from, due_to=due_to, status=state,
        scope=_task_scope(user, department_code), after_id=after_id, page_number=page_number, limit=limit,
    )


@rebuilt_router.get("/operation-tasks/schedule-context", response_model=ScheduleEnvelope)
def schedule_context(task_id: RowId, *, _user: ScheduleReader):
    _require_management_scope(_user)
    return tasks.schedule_context(task_id)


@rebuilt_router.put("/operation-tasks/product-schedule", response_model=ScheduleEnvelope)
def schedule_product(task_id: RowId, payload: ProductScheduleChange, *, user: CsrfUser, request_id: OperationKey):
    p.require_grant(user["permissions"], p.PLAN_SCHEDULE)
    return tasks.schedule_product(task_id, payload, request_id=request_id, actor=_management_actor(user))


@rebuilt_router.put("/operation-tasks/schedule", response_model=ScheduleEnvelope)
def schedule_task(task_id: RowId, payload: ScheduleChange, *, user: CsrfUser, request_id: OperationKey):
    p.require_grant(user["permissions"], p.PLAN_SCHEDULE)
    return tasks.schedule(task_id, payload, request_id=request_id, actor=_management_actor(user))


@rebuilt_router.get("/operation-tasks/process-sets", response_model=ProcessSetsEnvelope)
def list_process_sets(task_id: RowId, *, user: CurrentUser):
    scope = production_scope(user)
    if scope is None:
        p.require_grant(user["permissions"], p.PLAN_SCHEDULE)
    else:
        p.require_grant(user["permissions"], p.ROUTE_CONFIGURE, p.GRIND_ASSIGN)
    return tasks.process_set_options(task_id, scope=scope, selected_only=scope is not None and p.ROUTE_CONFIGURE not in user["permissions"])


@rebuilt_router.put("/operation-tasks/process-sets", response_model=ScheduleEnvelope)
def select_process_set(task_id: RowId, payload: ProcessSetChoice, *, user: CsrfUser, request_id: OperationKey):
    p.require_grant(user["permissions"], p.ROUTE_CONFIGURE)
    scope = production_scope(user)
    if scope is None:
        raise DomainViolation("permission_denied", "只有负责工序的部门可以选择工艺路线", status_code=403)
    return tasks.select_process_set(task_id, payload, request_id=request_id, actor=_actor(user))
