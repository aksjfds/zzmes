from application.organization import list_process_nodes
from core.authorization import CurrentUser, production_scope
from domain import permissions as p
from fastapi import APIRouter
from modules.organization.api import (
    list_departments,
    list_workshops,
)
from schemas.organization import (
    DepartmentResponse,
    OperationResponse,
    WorkshopLocations,
)

router = APIRouter(prefix="/production-departments", tags=["production-departments"])


@router.get("", response_model=list[DepartmentResponse])
def department_list(user: CurrentUser):
    p.require_grant(user['permissions'], p.PRODUCT_VIEW, p.PLAN_VIEW, p.PREPARATION_VIEW, p.PLAN_PROGRESS,
                    p.TASK_VIEW, p.DEPARTMENT_WORK_ORDER_VIEW,
                    p.HANDOFF_VIEW, p.HISTORY_VIEW, p.MATERIAL_VIEW, p.STOCK_VIEW,
                    p.LEDGER_VIEW, p.REQUEST_VIEW, p.QC_HISTORY,
                    p.WORKER_ADD, p.PROCESS_ADD, p.GRIND_WORKER_MANAGE, p.GRIND_PROCESS_MANAGE)
    return list_departments(user["department_code"])


@router.get("/process-nodes", response_model=list[OperationResponse])
def process_nodes(user: CurrentUser):
    p.require_grant(user['permissions'], p.PRODUCT_VIEW)
    return list_process_nodes()


@router.get("/workshops", response_model=WorkshopLocations)
def workshops(user: CurrentUser):
    p.require_grant(user['permissions'], p.GRIND_ASSIGN, p.REPAIR_ASSIGN, p.QC_ASSIGN, p.QC_INSPECT, p.QC_REINSPECT, p.REPAIR_RETURN,
                    p.WORKER_ADD, p.PROCESS_ADD, p.GRIND_WORKER_MANAGE, p.GRIND_PROCESS_MANAGE)
    return {'data': list_workshops(production_scope(user))}
