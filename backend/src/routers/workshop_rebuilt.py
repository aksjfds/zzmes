from typing import Annotated, Literal
from uuid import UUID

from application import workshop_rebuilt as workshop
from authorization import CsrfUser, CurrentUser, production_scope
from domain import permissions as p
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Header, Query, status
from schemas.rebuilt_materials import ReceiptInput
from schemas.rebuilt_workshop import (
    AssignmentList,
    CreateAssignmentInput,
    CreateRepairInput,
    DirectResultInput,
    DispatchExecutionList,
    DispatchMaterialList,
    DispatchWorkerList,
    InspectionDestinationEnvelope,
    InspectionList,
    InspectionSendInput,
    MainInspectionInput,
    QualityAssignmentInput,
    QualityAssignmentList,
    QualityResultInput,
    RepairList,
    ResultEnvelope,
    ResultTransferInput,
    ResultTransferList,
    SourceList,
    StampInput,
    WorkshopMutationEnvelope,
)

rebuilt_router = APIRouter(tags=["workshop-operations"])
OperationKey = Annotated[UUID, Header(alias="Idempotency-Key")]
DocumentNo = Annotated[str, Query(min_length=1, max_length=200)]
TaskId = Annotated[int, Query(gt=0, le=9_223_372_036_854_775_807)]
ExecutionType = Literal["assignment", "repair"]


def _actor(user, *permissions):
    p.require_grant(user["permissions"], *permissions)
    return OperationActor(user["id"], user["role"], production_scope(user), frozenset(user["permissions"]),
                          position=user["position"])


def _reference(execution_type):
    return f"{execution_type}_no"


@rebuilt_router.get("/workshop/assignments", response_model=AssignmentList)
def list_assignments(task_id: TaskId, *, user: CurrentUser, before_no: str | None = Query(None, min_length=1, max_length=200),
                     page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200)):
    return workshop.assignment_list(task_id, actor=_actor(user, p.DEPARTMENT_WORK_ORDER_VIEW), before_no=before_no, page_number=page_number, limit=limit)


@rebuilt_router.get("/workshop/repairs", response_model=RepairList)
def list_repairs(task_id: TaskId, *, user: CurrentUser, before_no: str | None = Query(None, min_length=1, max_length=200),
                 page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200)):
    return workshop.repair_list(task_id, actor=_actor(user, p.DEPARTMENT_WORK_ORDER_VIEW), before_no=before_no, page_number=page_number, limit=limit)


@rebuilt_router.get("/workshop/executions", response_model=DispatchExecutionList)
def dispatch_executions(*, user: CurrentUser, worker_code: str | None = Query(None, min_length=1, max_length=100),
                        balance_id: int | None = Query(None, gt=0, le=9_223_372_036_854_775_807),
                        pending: bool = False, cursor: str | None = Query(None, min_length=1, max_length=4096),
                        page_number: int | None = Query(None, ge=1, le=100_000_000),
                        limit: int = Query(20, ge=1, le=200)):
    return workshop.dispatch_executions(_actor(user, p.GRIND_ASSIGN), worker_code=worker_code,
                                        balance_id=balance_id, pending=pending, cursor=cursor,
                                        page_number=page_number, limit=limit)


@rebuilt_router.get("/workshop/assignments/workers", response_model=DispatchWorkerList)
def dispatch_workers(*, user: CurrentUser, keyword: str = Query("", max_length=100),
                     cursor: str | None = Query(None, min_length=1, max_length=4096),
                     page_number: int | None = Query(None, ge=1, le=100_000_000),
                     limit: int = Query(20, ge=1, le=200)):
    return workshop.dispatch_workers(_actor(user, p.GRIND_ASSIGN), keyword=keyword, cursor=cursor,
                                     page_number=page_number, limit=limit)


@rebuilt_router.get("/workshop/assignments/materials", response_model=DispatchMaterialList)
def dispatch_materials(*, user: CurrentUser, keyword: str = Query("", max_length=100),
                       workshop_code: str | None = Query(None, min_length=1, max_length=50),
                       cursor: str | None = Query(None, min_length=1, max_length=4096),
                       page_number: int | None = Query(None, ge=1, le=100_000_000),
                       limit: int = Query(20, ge=1, le=200)):
    return workshop.dispatch_materials(_actor(user, p.GRIND_ASSIGN), keyword=keyword, workshop_code=workshop_code,
                                       cursor=cursor, page_number=page_number, limit=limit)


@rebuilt_router.get("/workshop/assignments/stock-options", response_model=SourceList)
def assignment_stock_options(task_id: TaskId, *, user: CurrentUser,
                             balance_id: int | None = Query(None, gt=0, le=9_223_372_036_854_775_807),
                             process_code: str | None = Query(None, min_length=1, max_length=100),
                             after_id: int = Query(0, ge=0, le=9_223_372_036_854_775_807),
                             limit: int = Query(100, ge=1, le=500)):
    return workshop.assignment_stock_options(task_id, process_code, actor=_actor(user, p.GRIND_ASSIGN),
                                             after_id=after_id, limit=limit, balance_id=balance_id)


@rebuilt_router.get("/workshop/repairs/stock-options", response_model=SourceList)
def repair_stock_options(result_no: DocumentNo, *, user: CurrentUser):
    return workshop.repair_source_options(result_no.strip(), actor=_actor(user, p.GRIND_ASSIGN))


@rebuilt_router.post("/workshop/stamp-inputs", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def create_stamp_input(payload: StampInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.create_stamp_input(payload, actor=_actor(user, p.STAMP_INPUT), request_id=request_id)


@rebuilt_router.post("/workshop/assignments", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def dispatch(payload: CreateAssignmentInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.create_assignment(payload, actor=_actor(user, p.GRIND_ASSIGN), request_id=request_id)


@rebuilt_router.post("/workshop/repairs", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def repair(result_no: DocumentNo, payload: CreateRepairInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.create_repair(result_no.strip(), payload, actor=_actor(user, p.GRIND_ASSIGN), request_id=request_id)


@rebuilt_router.get("/workshop/executions/sources", response_model=SourceList)
def execution_sources(reference_type: Literal["assignment", "repair", "quality_assignment", "inspection"],
                      record_no: DocumentNo, *, user: CurrentUser):
    return workshop.execution_source_options(
        _reference(reference_type), record_no.strip(),
        actor=_actor(user, p.DEPARTMENT_WORK_ORDER_VIEW, p.GRIND_ISSUE, p.REPAIR_RETURN, p.QC_HISTORY,
                     p.QC_ASSIGN, p.QC_RECEIVE, p.QC_INSPECT, p.QC_REINSPECT),
    )


@rebuilt_router.get("/workshop/assignments/inspection-options", response_model=InspectionDestinationEnvelope)
def inspection_options(execution_type: ExecutionType, execution_no: DocumentNo, *, user: CurrentUser):
    return workshop.inspection_destinations(
        _reference(execution_type), execution_no.strip(), actor=_actor(user, p.GRIND_ISSUE, p.REPAIR_RETURN),
    )


@rebuilt_router.post("/quality/inspections/send-main", response_model=WorkshopMutationEnvelope)
def send_main_inspection(payload: MainInspectionInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.send_main_inspection(payload, actor=_actor(user, p.GRIND_ISSUE), request_id=request_id)


@rebuilt_router.post("/quality/inspections/send", response_model=WorkshopMutationEnvelope)
def send_inspection(execution_type: ExecutionType, execution_no: DocumentNo, payload: InspectionSendInput,
                    *, user: CsrfUser, request_id: OperationKey):
    return workshop.send_inspection(
        _reference(execution_type), execution_no.strip(), payload,
        actor=_actor(user, p.GRIND_ISSUE, p.REPAIR_RETURN), request_id=request_id,
    )


@rebuilt_router.post("/workshop/executions/result", response_model=WorkshopMutationEnvelope)
def record_direct_result(execution_type: ExecutionType, execution_no: DocumentNo, payload: DirectResultInput,
                         *, user: CsrfUser, request_id: OperationKey):
    return workshop.record_direct_result(
        _reference(execution_type), execution_no.strip(), payload,
        actor=_actor(user, p.GRIND_ISSUE, p.REPAIR_RETURN), request_id=request_id,
    )


@rebuilt_router.get("/quality/inspections", response_model=InspectionList)
def list_inspections(*, user: CurrentUser,
                     state: Literal["pending", "unassigned", "assigned", "inspected"] | None = None,
                     before_no: str | None = Query(None, min_length=1, max_length=200), page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200)):
    return workshop.inspection_list(actor=_actor(user, p.QC_HISTORY, p.QC_ASSIGN, p.QC_RECEIVE, p.QC_INSPECT, p.QC_REINSPECT),
                                    state=state, before_no=before_no, page_number=page_number, limit=limit)


@rebuilt_router.post("/quality/inspections/receive", response_model=WorkshopMutationEnvelope)
def receive_inspection(inspection_no: DocumentNo, payload: ReceiptInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.receive_inspection(inspection_no.strip(), payload, actor=_actor(user, p.QC_RECEIVE), request_id=request_id)


@rebuilt_router.get("/quality/inspections/assignments", response_model=QualityAssignmentList)
def list_inspection_assignments(inspection_no: DocumentNo, *, user: CurrentUser, before_no: str | None = Query(None, min_length=1, max_length=200),
                                limit: int = Query(50, ge=1, le=200)):
    return workshop.inspection_assignments(
        inspection_no.strip(), actor=_actor(user, p.QC_HISTORY, p.QC_ASSIGN, p.QC_INSPECT, p.QC_REINSPECT),
        before_no=before_no, limit=limit,
    )


@rebuilt_router.post("/quality/inspections/assignments", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def assign_inspection(inspection_no: DocumentNo, payload: QualityAssignmentInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.assign_inspection(inspection_no.strip(), payload, actor=_actor(user, p.QC_ASSIGN), request_id=request_id)


@rebuilt_router.post("/quality/inspections/result", response_model=WorkshopMutationEnvelope)
def record_inspection(quality_assignment_no: DocumentNo, payload: QualityResultInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.record_result(
        quality_assignment_no.strip(), payload, actor=_actor(user, p.QC_INSPECT, p.QC_REINSPECT), request_id=request_id,
    )


@rebuilt_router.post("/quality/result-transfers", response_model=WorkshopMutationEnvelope)
def open_result_transfer(result_no: DocumentNo, payload: ResultTransferInput, *, user: CsrfUser, request_id: OperationKey):
    permission = p.QC_GOOD if payload.result_type == "passed" else p.QC_REPAIR_ORIGINAL
    return workshop.open_transfer(result_no.strip(), payload, actor=_actor(user, permission), request_id=request_id)


@rebuilt_router.get("/quality/result-transfers", response_model=ResultTransferList)
def list_result_transfers(*, user: CurrentUser, state: Literal["pending", "received"] | None = "pending",
                         before_no: str | None = Query(None, min_length=1, max_length=200), page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200)):
    return workshop.result_transfer_list(
        actor=_actor(user, *p.RESULT_TRANSFER_READ), state=state, before_no=before_no, page_number=page_number, limit=limit,
    )


@rebuilt_router.get("/quality/results/detail", response_model=ResultEnvelope)
def result_detail(result_no: DocumentNo, *, user: CurrentUser):
    return workshop.result_detail(
        result_no.strip(), actor=_actor(user, p.DEPARTMENT_WORK_ORDER_VIEW, p.GRIND_ASSIGN, p.GRIND_ISSUE,
                                       p.REPAIR_RETURN, p.QC_HISTORY, p.QC_ASSIGN, p.QC_INSPECT, p.QC_REINSPECT),
    )


@rebuilt_router.post("/quality/result-transfers/receive", response_model=WorkshopMutationEnvelope)
def receive_result_transfer(move_no: DocumentNo, payload: ReceiptInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.receive_transfer(
        move_no.strip(), payload, actor=_actor(user, p.TRANSFER_CONFIRM, p.REPAIR_RECEIVE), request_id=request_id,
    )
