from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from schemas.plans import VersionSelection, PlanContract, Quantity, RowId

BusinessNo = Annotated[str, Field(min_length=1, max_length=200)]
CatalogCode = Annotated[str, Field(min_length=1, max_length=100)]
Note = Annotated[str, Field(max_length=1000)]
MaterialDocumentStatus = Literal["pending", "confirmed", "cancelled"]
MaterialDocumentKind = Literal["requisition", "operation_transfer", "warehouse_in", "scrap_in", "inspection", "return_transfer"]


class WarehouseTransferInput(PlanContract):
    stock_in_warehouse_id: RowId
    target_warehouse_code: CatalogCode
    quantity: Quantity


class RequestItemInput(PlanContract):
    stock_in_warehouse_id: RowId
    quantity: Quantity


class CreateMaterialRequestInput(PlanContract):
    warehouse_code: CatalogCode
    target_task_id: RowId
    items: list[RequestItemInput] = Field(min_length=1, max_length=200)


class OutboundItemInput(PlanContract):
    request_item_id: RowId
    quantity: Quantity


class OutboundHandoffInput(PlanContract):
    request_no: BusinessNo
    items: list[OutboundItemInput] | None = Field(default=None, min_length=1, max_length=200)


class InboundHandoffInput(PlanContract):
    result_no: BusinessNo | None = None
    repair_balance_id: RowId | None = None
    repair_quantity: Quantity | None = None
    additional_result_nos: list[BusinessNo] = Field(default_factory=list)
    result_type: Literal["passed", "scrap"]
    warehouse_code: CatalogCode
    entry_point_code: CatalogCode | None = None

    @model_validator(mode="after")
    def unique_results(self):
        if self.repair_balance_id is not None:
            if (self.result_type != "scrap" or self.result_no or self.additional_result_nos
                    or self.entry_point_code or self.repair_quantity is None):
                raise ValueError("更换的旧件只能按实际报废数量单独入库")
            return self
        if self.result_no is None or self.repair_quantity is not None:
            raise ValueError("请选择检验结果")
        numbers = [self.result_no, *self.additional_result_nos]
        if len(numbers) != len(set(numbers)):
            raise ValueError("同一检验结果不能重复入库")
        return self


class InternalHandoffInput(PlanContract):
    balance_id: RowId
    quantity: Quantity
    target_task_id: RowId


class ReceiptLine(PlanContract):
    line_no: RowId
    quantity: int = Field(strict=True, ge=0, le=9_007_199_254_740_991)


class ReceiptInput(PlanContract):
    lines: list[ReceiptLine] = Field(min_length=1)
    note: Note | None = None


class MaterialDocumentActionInput(PlanContract):
    action: Literal["confirm", "cancel"]
    reason: str | None = Field(default=None, min_length=1, max_length=500)
    lines: list[ReceiptLine] | None = Field(default=None, min_length=1)
    note: Note | None = None

    @model_validator(mode="after")
    def validate_action(self):
        if self.action == "confirm" and (not self.lines or self.reason is not None):
            raise ValueError("确认接收时须填写实收数量")
        if self.action == "cancel" and (self.lines is not None or self.note is not None):
            raise ValueError("取消单据不能提交接收信息")
        return self


class MaterialOperationData(PlanContract):
    record_kind: Literal["manual_stock", "warehouse_transfer", "purchase_receipt", "material_request", "material_move", "inspection", "sales_shipment"]
    record_no: str
    quantity: int
    state: str


class MaterialOperationEnvelope(PlanContract):
    data: MaterialOperationData


class BinRow(PlanContract):
    purpose: Literal["finished", "scrap", "material"]
    code: str
    name: str
    department_code: str


class BinListEnvelope(PlanContract):
    data: list[BinRow]


class CompletedProcessRow(PlanContract):
    process_code: str


class StockRow(PlanContract):
    product_name: str
    item_name: str
    warehouse_name: str
    stock_in_warehouse_id: int
    stock_id: int
    warehouse_code: str
    department_code: str
    product_code: str
    finishing_code: str
    version: str
    item_code: str
    progress_id: int
    entry_point_code: str | None
    process_task_id: int | None
    freeze_task_id: int | None = None
    completed_operations: list[str]
    completed_operation_names: list[str] = Field(default_factory=list)
    completed_process_names: list[str] = Field(default_factory=list)
    completed_processes: list[CompletedProcessRow]
    quality_status: str
    quantity: int


class StockListEnvelope(PlanContract):
    data: list[StockRow]
    total: int | None = None
    next_after_id: int | None


class RequestStockRow(StockRow):
    request_remaining: int


class RequestStockList(StockListEnvelope):
    data: list[RequestStockRow]


class RequestTask(PlanContract):
    frozen: bool
    id: int
    plan_no: str
    product_code: str
    finishing_code: str
    version: str
    item_code: str
    item_name: str
    operation_node_code: str
    due_date: date | None
    occurrence: int


class RequestTaskList(PlanContract):
    data: list[RequestTask]
    next_after_id: int | None


class MaterialSourceRow(PlanContract):
    inbound_no: str | None = None
    inbound_quantity: int | None = None
    received_at: datetime
    source_ledger_line_id: int
    quantity: int


class MaterialSourceList(PlanContract):
    available_quantity: int
    data: list[MaterialSourceRow]
    next_after_id: int | None


class RequestItemRow(PlanContract):
    issued_quantity: int | None = None
    product_name: str
    finishing_code: str
    version: str
    item_name: str
    product_code: str
    item_code: str
    id: int
    line_no: int
    stock_in_warehouse_id: int
    quantity: int


class MaterialRequestRow(PlanContract):
    cancel_ledger_no: str | None
    can_issue: bool
    frozen: bool
    department_code: str
    warehouse_name: str
    plan_no: str
    operation_node_code: str
    no: str
    warehouse_code: str
    target_task_id: int
    created_at: datetime
    move_no: str | None
    move_state: MaterialDocumentStatus | None
    items: list[RequestItemRow]


class MaterialRequestEnvelope(PlanContract):
    data: MaterialRequestRow


class MaterialRequestListEnvelope(PlanContract):
    data: list[MaterialRequestRow]
    total: int | None = None
    next_before_no: str | None


class MaterialDocumentLineRow(PlanContract):
    frozen: bool
    received_quantity: int | None
    product_code: str
    finishing_code: str
    version: str
    product_name: str | None
    item_name: str | None
    plan_no: str | None
    source_operation: str | None
    target_operation: str | None
    next_step: str | None = None
    source_bin: str | None
    target_bin: str | None
    result_qc: str | None
    inspection_no: str | None
    item_code: str
    id: int
    line_no: int
    stock_id: int
    target_stock_id: int
    source_stock_in_operation_id: int | None
    source_stock_in_warehouse_id: int | None
    target_task_id: int | None
    target_warehouse_code: str | None
    target_progress_id: int
    quantity: int
    request_item_id: int | None
    inspection_result_no: str | None
    result_type: str | None


class MaterialDocumentRow(PlanContract):
    issuer_name: str | None = None
    receiver_name: str | None = None
    worker_name: str | None
    receipt_note: str | None
    qc_node_code: str | None
    process_name: str | None
    no: str
    document_type: MaterialDocumentKind
    state: MaterialDocumentStatus
    inspection_type: Literal["main", "process", "freeze"] | None = None
    sent_at: datetime | None
    can_confirm: bool
    can_cancel: bool
    assignment_no: str | None = None
    request_no: str | None
    from_department_code: str
    to_department_code: str
    created_at: datetime
    received_at: datetime | None
    lines: list[MaterialDocumentLineRow]


class MaterialDocumentEnvelope(PlanContract):
    data: MaterialDocumentRow


class MaterialDocumentListEnvelope(PlanContract):
    data: list[MaterialDocumentRow]
    total: int | None = None
    next_before_no: str | None


class QualitySource(PlanContract):
    plan_no: str
    inspection_no: str
    qc_node_code: str
    quantity: int


class QualityMaterial(PlanContract):
    sources: list[QualitySource]
    frozen_plan_nos: list[str] | None
    product_name: str
    id: int
    result_type: Literal["passed", "scrap"]
    result_nos: list[str]
    plan_nos: list[str]
    quantity: int
    product_code: str
    finishing_code: str
    version: str
    item_code: str
    item_name: str


class QualityMaterialList(PlanContract):
    data: list[QualityMaterial]
    total: int | None
    next_cursor: str | None


class InboundOption(PlanContract):
    entry_point_code: str | None
    target_item_code: str
    warehouse_codes: list[str]


class InboundOptions(PlanContract):
    data: list[InboundOption]


class TransferOption(PlanContract):
    task_id: int
    node_code: str
    item_code: str
    operation_node_code: str


class TransferOptions(PlanContract):
    data: list[TransferOption]


class StockVersion(VersionSelection):
    product_name: str
    finishing_name: str


class EntryOperation(PlanContract):
    node_code: str
    operation_node_code: str


class StockEntryOption(PlanContract):
    item_code: str
    item_name: str
    entry_point_code: str | None
    operations: list[str]
    request_nodes: list[EntryOperation]
    processing_nodes: list[EntryOperation]


class StockEntrySelection(VersionSelection):
    warehouse_code: CatalogCode


class ManualStockInput(StockEntrySelection):
    completed_operations: list[CatalogCode] = Field(default_factory=list)
    item_code: CatalogCode
    entry_point_code: CatalogCode | None = None
    quantity: Quantity
    note: Note | None = None


class PurchaseReceiptInput(PlanContract):
    task_id: RowId
    warehouse_code: CatalogCode
    purchase_no: BusinessNo | None = None
    quantity: Quantity
    received: Quantity
    accepted: int = Field(strict=True, ge=0, le=9_007_199_254_740_991)
    returned: int = Field(strict=True, ge=0, le=9_007_199_254_740_991)
    note: Note | None = None

    @model_validator(mode="after")
    def validate_counts(self):
        if self.received != self.accepted + self.returned:
            raise ValueError("实收和退货数量之和须等于接收数量")
        if self.returned and not self.note:
            raise ValueError("退货须填写备注")
        return self


class OpenPurchase(PlanContract):
    no: str
    quantity: int
    remaining: int


class PurchaseTask(PlanContract):
    frozen: bool
    id: int
    plan_no: str
    product_code: str
    finishing_code: str
    version: str
    item_code: str
    item_name: str
    task_quantity: int
    purchases: list[OpenPurchase]


class PurchaseOptions(PlanContract):
    data: list[PurchaseTask]
    next_after_id: int | None
    bins: list[dict[str, str]]
