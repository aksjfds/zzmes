from typing import Annotated

from application import department_workspace
from authorization import CurrentUser, production_scope
from domain import permissions as p
from fastapi import APIRouter, Query
from schemas.rebuilt_plans import OperationTaskListEnvelope
from schemas.rebuilt_workspace import ArrangementFilters, ProductionDepartment

rebuilt_router = APIRouter(prefix="/departments", tags=["department-workspace"])


@rebuilt_router.get("/{department_code}/work-orders", response_model=OperationTaskListEnvelope)
def list_arrangement(
    department_code: ProductionDepartment, filters: Annotated[ArrangementFilters, Query()], *, user: CurrentUser,
):
    scope = production_scope(user)
    if scope is None:
        p.require_grant(user["permissions"], p.PLAN_VIEW, p.PLAN_PROGRESS)
    else:
        p.require_grant(user["permissions"], p.DEPARTMENT_WORK_ORDER_VIEW)
    return department_workspace.list_arrangement(department_code, filters, scope=scope)
