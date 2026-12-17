from typing import Annotated

from application import organization
from authorization import CsrfUser, CurrentUser, production_scope
from domain import permissions as p
from fastapi import APIRouter, Path, Query
from schemas.workshop_catalog import (
    RebuiltProcessCreate,
    RebuiltProcessQuery,
    RebuiltProcessRecord,
    RebuiltProcessRecords,
    RebuiltWorkerCreate,
    RebuiltWorkerInput,
    RebuiltWorkerQuery,
    RebuiltWorkerRecord,
    RebuiltWorkerRecords,
    WorkshopRecordInput,
)

rebuilt_router = APIRouter(prefix="/workshop-catalog", tags=["workshop-catalog"])
CatalogCode = Annotated[str, Path(min_length=1, max_length=100)]
OperationNodeFilter = Annotated[str | None, Query(min_length=1, max_length=100)]


def _records(kind, filters, user):
    permission = p.GRIND_WORKER_MANAGE if kind == "workers" else p.GRIND_PROCESS_MANAGE
    p.require_grant(user["permissions"], permission, p.WORKSHOP_CATALOG_VIEW, p.GRIND_ASSIGN,
                    p.QC_ASSIGN, p.QC_INSPECT, p.QC_REINSPECT, p.GRIND_STATS)
    return organization.list_staff(kind, filters, scope=production_scope(user))


@rebuilt_router.get("/workers", response_model=RebuiltWorkerRecords)
def workers(filters: Annotated[RebuiltWorkerQuery, Query()], *, user: CurrentUser):
    return _records("workers", filters, user)


@rebuilt_router.get("/processes", response_model=RebuiltProcessRecords)
def processes(filters: Annotated[RebuiltProcessQuery, Query()], *, user: CurrentUser):
    return _records("processes", filters, user)


@rebuilt_router.post("/workers", response_model=RebuiltWorkerRecord)
def create_worker(payload: RebuiltWorkerCreate, *, user: CsrfUser, operation_node_code: OperationNodeFilter = None):
    p.require_grant(user["permissions"], p.GRIND_WORKER_MANAGE)
    return organization.save_staff("workers", payload.code, payload, create=True,
                                   scope=production_scope(user), operation_node_code=operation_node_code)


@rebuilt_router.put("/workers/{code:path}", response_model=RebuiltWorkerRecord)
def update_worker(code: CatalogCode, payload: RebuiltWorkerInput, *, user: CsrfUser,
                  operation_node_code: OperationNodeFilter = None):
    p.require_grant(user["permissions"], p.GRIND_WORKER_MANAGE)
    return organization.save_staff("workers", code, payload, create=False,
                                   scope=production_scope(user), operation_node_code=operation_node_code)


@rebuilt_router.post("/processes", response_model=RebuiltProcessRecord)
def create_process(payload: RebuiltProcessCreate, *, user: CsrfUser, operation_node_code: OperationNodeFilter = None):
    p.require_grant(user["permissions"], p.GRIND_PROCESS_MANAGE)
    return organization.save_staff("processes", payload.code, payload, create=True,
                                   scope=production_scope(user), operation_node_code=operation_node_code)


@rebuilt_router.put("/processes/{code:path}", response_model=RebuiltProcessRecord)
def update_process(code: CatalogCode, payload: WorkshopRecordInput, *, user: CsrfUser,
                   operation_node_code: OperationNodeFilter = None):
    p.require_grant(user["permissions"], p.GRIND_PROCESS_MANAGE)
    return organization.save_staff("processes", code, payload, create=False,
                                   scope=production_scope(user), operation_node_code=operation_node_code)
