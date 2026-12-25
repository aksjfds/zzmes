from typing import Annotated, Literal
from uuid import UUID

from application import materials_rebuilt as materials
from authorization import CsrfUser, CurrentUser, production_scope
from domain import permissions as p
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Header, Query, status
from schemas.rebuilt_shipments import HandoffListEnvelope
from schemas.rebuilt_materials import (
    BinListEnvelope,
    CreateMaterialRequestInput,
    MaterialDocumentActionInput,
    MaterialDocumentEnvelope,
    MaterialDocumentKind,
    MaterialDocumentStatus,
    InboundHandoffInput,
    InboundOptions,
    InternalHandoffInput,
    MaterialOperationEnvelope,
    MaterialRequestListEnvelope,
    OutboundHandoffInput,
    ManualStockInput,
    WarehouseTransferInput,
    StockEdition,
    StockEntryOption,
    StockEntrySelection,
    PurchaseOptions,
    PurchaseReceiptInput,
    QualityMaterialList,
    RequestTaskList,
    RequestStockList,
    StockListEnvelope,
)

rebuilt_router = APIRouter(tags=["material-documents"])
OperationKey = Annotated[UUID, Header(alias="Idempotency-Key")]
DocumentNo = Annotated[str, Query(min_length=1, max_length=200)]
RowId = Annotated[int, Query(gt=0, le=9_223_372_036_854_775_807)]
AfterId = Annotated[int, Query(ge=0, le=9_223_372_036_854_775_807)]
Limit = Annotated[int, Query(ge=1, le=200)]


def _actor(user, *permissions):
    if permissions:
        p.require_grant(user["permissions"], *permissions)
    return OperationActor(user["id"], user["role"], production_scope(user), frozenset(user["permissions"]),
                          position=user["position"])


@rebuilt_router.get("/materials/quality", response_model=QualityMaterialList)
def quality_materials(*, user: CurrentUser, cursor: str | None = Query(None, min_length=1, max_length=4096),
                      page_number: int | None = Query(None, ge=1, le=100_000_000), limit: Limit = 50):
    return materials.quality_materials(_actor(user), cursor=cursor, page_number=page_number, limit=limit)


@rebuilt_router.get("/warehouse-stock", response_model=StockListEnvelope)
def warehouse_stock(*, user: CurrentUser, warehouse_code: str | None = Query(None, min_length=1, max_length=100),
                    page_number: int | None = Query(None, ge=1, le=100_000_000),
                    after_id: AfterId = 0, limit: Limit = 100):
    return materials.list_stock(_actor(user, p.STOCK_VIEW), warehouse_code=warehouse_code,
                                page_number=page_number, after_id=after_id, limit=limit)


@rebuilt_router.get("/warehouse-stock/bins", response_model=BinListEnvelope)
def warehouse_bins(*, user: CurrentUser):
    return materials.list_bins(_actor(user))


@rebuilt_router.get("/material-requests/task-options", response_model=RequestTaskList)
def request_tasks(*, user: CurrentUser, keyword: str = Query("", max_length=200),
                  after_id: AfterId = 0, limit: Limit = 50):
    return materials.request_tasks(_actor(user, p.REQUEST_CREATE), keyword=keyword, after_id=after_id, limit=limit)


@rebuilt_router.get("/material-requests/stock-options", response_model=RequestStockList)
def stock_options(task_id: RowId, *, user: CurrentUser, warehouse_code: str | None = Query(None, min_length=1, max_length=100),
                  after_id: AfterId = 0, limit: Limit = 100):
    return materials.request_stock(task_id, actor=_actor(user, p.REQUEST_CREATE), warehouse_code=warehouse_code,
                                   after_id=after_id, limit=limit)


@rebuilt_router.get("/material-requests", response_model=MaterialRequestListEnvelope)
def requests(*, user: CurrentUser, before_no: str | None = Query(None, min_length=1, max_length=200),
             page_number: int | None = Query(None, ge=1, le=100_000_000), limit: Limit = 50, pending_only: bool = False):
    grants = (p.REQUEST_VIEW, p.REQUEST_TICKET) if pending_only else (p.REQUEST_VIEW,)
    return materials.list_requests(_actor(user, *grants),
                                    before_no=before_no, page_number=page_number, limit=limit, pending_only=pending_only)


@rebuilt_router.post("/material-requests", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def request_stock(payload: CreateMaterialRequestInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.create_request(payload, actor=_actor(user, p.REQUEST_CREATE), request_id=request_id)


@rebuilt_router.get("/material-documents", response_model=HandoffListEnvelope)
def material_documents(*, user: CurrentUser, before_no: str | None = Query(None, min_length=1, max_length=200),
             page_number: int | None = Query(None, ge=1, le=100_000_000), limit: Limit = 50,
             history: bool | None = None, descending: bool = True,
             state: MaterialDocumentStatus | Literal["sales_pending", "sales_confirmed"] | None = None,
             kind: MaterialDocumentKind | Literal["sales_shipment"] | None = None,
             include_qc: bool = True, include_sales: bool = False):
    return materials.list_material_documents(_actor(user), before_no=before_no, include_qc=include_qc, include_sales=include_sales,
                                    page_number=page_number, limit=limit, state=state, kind=kind,
                                    history=history, descending=descending)


@rebuilt_router.get("/material-documents/detail", response_model=MaterialDocumentEnvelope)
def material_document_detail(document_no: DocumentNo, *, user: CurrentUser, purpose: Literal["read", "print", "scan"] = "read"):
    if purpose == "print":
        p.require_grant(user["permissions"], p.DOCUMENT_PRINT)
    return materials.get_material_document(document_no, actor=_actor(user), scan=purpose == "scan")


def _inbound_actor(user, result_type):
    if result_type == "passed":
        return _actor(user, p.QC_IN)
    return _actor(user, p.QC_SCRAP if user["department_code"] == "qc" else p.SCRAP_IN)


@rebuilt_router.get("/material-documents/inbound-options", response_model=InboundOptions)
def inbound_options(result_no: DocumentNo | None = None, *, user: CurrentUser,
                    result_type: Literal["passed", "scrap"] = "passed", repair_balance_id: RowId | None = None):
    return materials.result_destinations(result_no, result_type, actor=_inbound_actor(user, result_type),
                                         repair_balance_id=repair_balance_id)


@rebuilt_router.post("/material-documents/inbound", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def inbound(payload: InboundHandoffInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.create_inbound(payload, actor=_inbound_actor(user, payload.result_type), request_id=request_id)


@rebuilt_router.post("/material-documents/outbound", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def outbound(payload: OutboundHandoffInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.create_outbound(payload, actor=_actor(user, p.REQUEST_TICKET), request_id=request_id)


@rebuilt_router.post("/material-documents/internal", response_model=MaterialOperationEnvelope, status_code=status.HTTP_201_CREATED)
def internal(payload: InternalHandoffInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.create_internal(payload, actor=_actor(user, p.HANDOFF_CREATE), request_id=request_id)


@rebuilt_router.post("/material-documents/actions", response_model=MaterialOperationEnvelope)
def material_document_action(document_no: DocumentNo, payload: MaterialDocumentActionInput, *, user: CsrfUser, request_id: OperationKey):
    grants = {
        "cancel": (p.HANDOFF_CANCEL, p.HANDOFF_CANCEL_OTHERS, p.HANDOFF_CANCEL_INCOMING),
        "confirm": tuple(p.ORDINARY_RECEIVE.values()),
    }
    return materials.act_document(document_no, payload, actor=_actor(user, *grants[payload.action]), request_id=request_id)


@rebuilt_router.get("/warehouse-stock/editions", response_model=list[StockEdition])
def stock_editions(*, user: CurrentUser, keyword: Annotated[str, Query(max_length=200)] = ""):
    return materials.stock_editions(_actor(user, p.WAREHOUSE_MANUAL), keyword)


@rebuilt_router.get("/warehouse-stock/entry-options", response_model=list[StockEntryOption])
def stock_entry_options(payload: Annotated[StockEntrySelection, Query()], *, user: CurrentUser):
    return materials.stock_entry_options(_actor(user, p.WAREHOUSE_MANUAL), payload)


@rebuilt_router.post("/warehouse-stock/transfers", response_model=MaterialOperationEnvelope, status_code=201)
def transfer_stock(payload: WarehouseTransferInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.transfer_stock(payload, request_id=request_id, actor=_actor(user, p.WAREHOUSE_TRANSFER))


@rebuilt_router.post("/warehouse-stock/entries", response_model=MaterialOperationEnvelope, status_code=201)
def register_stock(payload: ManualStockInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.register_stock(payload, request_id=request_id, actor=_actor(user, p.WAREHOUSE_MANUAL))


@rebuilt_router.get("/warehouse-stock/purchase-options", response_model=PurchaseOptions)
def purchase_options(*, user: CurrentUser, after_id: AfterId = 0, limit: Limit = 100,
                     keyword: str = Query("", max_length=100)):
    return materials.purchase_options(_actor(user, p.PURCHASE_RECEIVE), after_id, limit, keyword.strip())


@rebuilt_router.post("/warehouse-stock/purchases", response_model=MaterialOperationEnvelope, status_code=201)
def receive_purchase(payload: PurchaseReceiptInput, *, user: CsrfUser, request_id: OperationKey):
    return materials.receive_purchase(payload, request_id=request_id, actor=_actor(user, p.PURCHASE_RECEIVE))
