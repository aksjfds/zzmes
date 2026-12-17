from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from schemas.rebuilt_plans import PlanContract, Quantity, RowId

BusinessNo = Annotated[str, Field(min_length=1, max_length=200)]
CatalogCode = Annotated[str, Field(min_length=1, max_length=100)]
Note = Annotated[str, Field(max_length=1000)]
MaterialDocumentStatus = Literal["unsent", "pending", "confirmed", "cancelled"]
MaterialDocumentKind = Literal["requisition", "operation_transfer", "warehouse_in", "scrap_in", "inspection", "passed_transfer", "repair_transfer"]


class WarehouseSource(PlanContract):
    source_ledger_line_id: RowId
    quantity: Quantity


class RequestItemInput(PlanContract):
    stock_in_warehouse_id: RowId
    quantity: Quantity


class CreateMaterialRequestInput(PlanContract):
    warehouse_code: CatalogCode
    target_task_id: RowId
    items: list[RequestItemInput] = Field(min_length=1, max_length=200)


class RequestItemSources(PlanContract):
    request_item_id: RowId
    sources: list[WarehouseSource] = Field(min_length=1, max_length=1000)


class OutboundHandoffInput(PlanContract):
    request_no: BusinessNo
    items: list[RequestItemSources] = Field(min_length=1, max_length=200)


class InboundHandoffInput(PlanContract):
    result_no: BusinessNo
    additional_result_nos: list[BusinessNo] = Field(default_factory=list)
    result_type: Literal["passed", "scrap"]
    warehouse_code: CatalogCode
    entry_point_code: CatalogCode | None = None

    @model_validator(mode="after")
    def unique_results(self):
        numbers = [self.result_no, *self.additional_result_nos]
        if len(numbers) != len(set(numbers)):
            raise ValueError("同一检验结果不能重复入库")
        return self


class InternalHandoffInput(PlanContract):
    result_no: BusinessNo
    target_task_id: RowId


class ReceiptLine(PlanContract):
    line_no: RowId
    quantity: int = Field(strict=True, ge=0, le=9_007_199_254_740_991)


class ReceiptInput(PlanContract):
    lines: list[ReceiptLine] = Field(min_length=1)
    note: Note | None = None


class MaterialDocumentActionInput(PlanContract):
    action: Literal["send", "confirm", "cancel"]
    reason: str | None = Field(default=None, min_length=1, max_length=500)
    lines: list[ReceiptLine] | None = Field(default=None, min_length=1)
    note: Note | None = None

    @model_validator(mode="after")
    def validate_action(self):
        if self.action == "send" and any(value is not None for value in (self.reason, self.lines, self.note)):
            raise ValueError("发出时不能提交取消或接收信息")
        if self.action == "confirm" and (not self.lines or self.reason is not None):
            raise ValueError("确认接收时须填写实收数量")
        if self.action == "cancel" and (self.lines is not None or self.note is not None):
            raise ValueError("取消单据不能提交接收信息")
        return self


class MaterialOperationData(PlanContract):
    record_kind: Literal["material_request", "material_move", "inspection", "sales_shipment"]
    record_no: str
    quantity: int
    state: str


class MaterialOperationEnvelope(PlanContract):
    data: MaterialOperationData


class BinRow(PlanContract):
    code: str
    name: str
    department_code: str


class BinListEnvelope(PlanContract):
    data: list[BinRow]


class CompletedProcessRow(PlanContract):
    process_code: str


class StockRow(PlanContract):
    item_name: str
    warehouse_name: str
    stock_in_warehouse_id: int
    stock_id: int
    warehouse_code: str
    department_code: str
    product_code: str
    version: str
    edition: str
    item_code: str
    progress_id: int
    entry_point_code: str | None
    process_task_id: int | None
    completed_operations: list[str]
    completed_processes: list[CompletedProcessRow]
    quality_status: str
    quantity: int
    reserved_quantity: int
    available_quantity: int


class StockListEnvelope(PlanContract):
    data: list[StockRow]
    total: int | None = None
    next_after_id: int | None


class RequestTask(PlanContract):
    id: int
    plan_no: str
    product_code: str
    version: str
    edition: str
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
    reserved_quantity: int
    available_quantity: int


class MaterialSourceList(PlanContract):
    data: list[MaterialSourceRow]
    next_after_id: int | None


class RequestItemRow(PlanContract):
    product_name: str
    version: str
    edition: str
    item_name: str
    product_code: str
    item_code: str
    id: int
    line_no: int
    stock_in_warehouse_id: int
    quantity: int


class MaterialRequestRow(PlanContract):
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
    received_quantity: int | None
    product_code: str
    version: str
    edition: str
    product_name: str | None
    item_name: str | None
    plan_no: str | None
    source_operation: str | None
    target_operation: str | None
    source_bin: str | None
    target_bin: str | None
    result_qc: str | None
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
    inspection_type: Literal["main", "process"] | None = None
    sent_at: datetime | None
    can_send: bool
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


class QualityMaterial(PlanContract):
    id: int
    result_type: Literal["passed", "scrap"]
    result_nos: list[str]
    plan_nos: list[str]
    quantity: int
    product_code: str
    version: str
    edition: str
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
