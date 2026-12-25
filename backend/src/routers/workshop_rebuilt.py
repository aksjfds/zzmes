from typing import Annotated, Literal
from uuid import UUID

from application import workshop_rebuilt as workshop
from authorization import CsrfUser, CurrentUser, production_scope
from domain import permissions as p
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Header, Query, status
from schemas.rebuilt_materials import ReceiptInput
from schemas.rebuilt_workshop import (
    CreateAssignmentInput,
    CreateRepairInput,
    DirectResultInput,
    DispatchExecutionList,
    DispatchMaterialList,
    InspectionDestinationEnvelope,
    InspectionList,
    InspectionSendInput,
    FreezeTransferInput,
    MainInspectionInput,
    QualityAssignmentInput,
    QualityAssignmentList,
    QualityResultInput,
    RepairSourceList,
    ResultEnvelope,
    ResultTransferInput,
    SourceList,
    StampInput,
    StampOutput,
    StampReinspection,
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


def _submission_actor(user, execution_type):
    return _actor(user, p.REPAIR_RETURN) if execution_type == "repair" else _actor(user, p.GRIND_ISSUE, p.MAIN_INSPECTION)


@rebuilt_router.get("/workshop/executions", response_model=DispatchExecutionList)
def dispatch_executions(*, user: CurrentUser, worker_code: str | None = Query(None, min_length=1, max_length=100),
                        balance_id: int | None = Query(None, gt=0, le=9_223_372_036_854_775_807),
                        pending: bool = False, cursor: str | None = Query(None, min_length=1, max_length=4096),
                        page_number: int | None = Query(None, ge=1, le=100_000_000),
                        limit: int = Query(20, ge=1, le=200)):
    actor = _actor(user, *p.DISPATCH_READ)
    return workshop.dispatch_executions(actor, worker_code=worker_code,
                                        balance_id=balance_id, pending=pending, cursor=cursor,
                                        page_number=page_number, limit=limit)


@rebuilt_router.get("/workshop/assignments/materials", response_model=DispatchMaterialList)
def dispatch_materials(*, user: CurrentUser, keyword: str = Query("", max_length=100),
                       workshop_code: str | None = Query(None, min_length=1, max_length=50),
                       cursor: str | None = Query(None, min_length=1, max_length=4096),
                       page_number: int | None = Query(None, ge=1, le=100_000_000),
                       limit: int = Query(20, ge=1, le=200)):
    actor = _actor(user, *p.DISPATCH_READ)
    return workshop.dispatch_materials(actor, keyword=keyword, workshop_code=workshop_code,
                                       cursor=cursor, page_number=page_number, limit=limit)


@rebuilt_router.get("/workshop/assignments/stock-options", response_model=SourceList)
def assignment_stock_options(task_id: TaskId, *, user: CurrentUser,
                             balance_id: int | None = Query(None, gt=0, le=9_223_372_036_854_775_807),
                             process_code: str | None = Query(None, min_length=1, max_length=100),
                             after_id: int = Query(0, ge=0, le=9_223_372_036_854_775_807),
                             limit: int = Query(100, ge=1, le=500)):
    return workshop.assignment_stock_options(task_id, process_code, actor=_actor(user, p.GRIND_ASSIGN),
                                             after_id=after_id, limit=limit, balance_id=balance_id)


@rebuilt_router.get("/workshop/repairs/stock-options", response_model=RepairSourceList)
def repair_stock_options(result_no: DocumentNo, *, user: CurrentUser):
    return workshop.repair_source_options(result_no.strip(), actor=_actor(user, p.REPAIR_ASSIGN))


@rebuilt_router.post("/workshop/stamp-inputs", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def create_stamp_input(payload: StampInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.create_stamp_input(payload, actor=_actor(user, p.STAMP_INPUT), request_id=request_id)


@rebuilt_router.post("/workshop/assignments", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def dispatch(payload: CreateAssignmentInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.create_assignment(payload, actor=_actor(user, p.GRIND_ASSIGN), request_id=request_id)


@rebuilt_router.post("/workshop/repairs", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def repair(result_no: DocumentNo, payload: CreateRepairInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.create_repair(result_no.strip(), payload, actor=_actor(user, p.REPAIR_ASSIGN), request_id=request_id)


@rebuilt_router.get("/workshop/assignments/inspection-options", response_model=InspectionDestinationEnvelope)
def inspection_options(execution_type: ExecutionType, execution_no: DocumentNo, *, user: CurrentUser):
    return workshop.inspection_destinations(
        _reference(execution_type), execution_no.strip(),
        actor=_submission_actor(user, execution_type),
    )


@rebuilt_router.post("/quality/inspections/send-freeze", response_model=WorkshopMutationEnvelope)
def send_freeze_transfer(payload: FreezeTransferInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.send_freeze_transfer(payload, actor=_actor(user, p.FREEZE_TRANSFER), request_id=request_id)


@rebuilt_router.post("/quality/inspections/send-main", response_model=WorkshopMutationEnvelope)
def send_main_inspection(payload: MainInspectionInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.send_main_inspection(payload, actor=_actor(user, p.MAIN_INSPECTION), request_id=request_id)


@rebuilt_router.post("/quality/inspections/send", response_model=WorkshopMutationEnvelope)
def send_inspection(execution_type: ExecutionType, execution_no: DocumentNo, payload: InspectionSendInput,
                    *, user: CsrfUser, request_id: OperationKey):
    return workshop.send_inspection(
        _reference(execution_type), execution_no.strip(), payload,
        actor=_submission_actor(user, execution_type), request_id=request_id,
    )


@rebuilt_router.post("/workshop/executions/result", response_model=WorkshopMutationEnvelope)
def record_direct_result(execution_type: ExecutionType, execution_no: DocumentNo, payload: DirectResultInput,
                         *, user: CsrfUser, request_id: OperationKey):
    return workshop.record_direct_result(
        _reference(execution_type), execution_no.strip(), payload,
        actor=_actor(user, p.REPAIR_RESULT if execution_type == "repair" else p.GRIND_RESULT), request_id=request_id,
    )


@rebuilt_router.get("/quality/inspections", response_model=InspectionList)
def list_inspections(*, user: CurrentUser,
                     state: Literal["pending", "unassigned", "assigned", "inspected"] | None = None,
                     before_no: str | None = Query(None, min_length=1, max_length=200), page_number: int | None = Query(None, ge=1, le=100_000_000), limit: int = Query(50, ge=1, le=200)):
    return workshop.inspection_list(actor=_actor(user, *p.INSPECTION_READ),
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
    return workshop.open_transfer(result_no.strip(), payload, actor=_actor(user, p.RETURN_CREATE), request_id=request_id)


@rebuilt_router.get("/quality/results/detail", response_model=ResultEnvelope)
def result_detail(result_no: DocumentNo, *, user: CurrentUser):
    return workshop.result_detail(
        result_no.strip(), actor=_actor(user, p.DEPARTMENT_WORK_ORDER_VIEW, *p.DISPATCH_READ,
                                       p.QC_HISTORY, p.QC_ASSIGN, p.QC_INSPECT, p.QC_REINSPECT),
    )


@rebuilt_router.post("/quality/result-transfers/receive", response_model=WorkshopMutationEnvelope)
def receive_result_transfer(move_no: DocumentNo, payload: ReceiptInput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.receive_transfer(
        move_no.strip(), payload, actor=_actor(user, p.RETURN_RECEIVE), request_id=request_id,
    )


@rebuilt_router.get("/workshop/stamp-outputs", response_model=InspectionDestinationEnvelope)
def stamp_targets(task_id: TaskId, *, user: CurrentUser):
    return workshop.stamp_targets(task_id, _actor(user, p.STAMP_OUTPUT))


@rebuilt_router.post("/workshop/stamp-outputs", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def create_stamp_output(payload: StampOutput, *, user: CsrfUser, request_id: OperationKey):
    return workshop.create_stamp_output(payload, actor=_actor(user, p.STAMP_OUTPUT), request_id=request_id)


@rebuilt_router.post("/workshop/stamp-reinspections", response_model=WorkshopMutationEnvelope, status_code=status.HTTP_201_CREATED)
def reinspect_stamp(result_no: DocumentNo, payload: StampReinspection, *, user: CsrfUser, request_id: OperationKey):
    return workshop.reinspect_stamp(result_no.strip(), payload, actor=_actor(user, p.STAMP_REINSPECT), request_id=request_id)
