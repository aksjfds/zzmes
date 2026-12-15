from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from schemas.rebuilt_plans import PlanContract, Quantity, RowId

BusinessNo = Annotated[str, Field(min_length=1, max_length=200)]
CatalogCode = Annotated[str, Field(min_length=1, max_length=100)]
Note = Annotated[str, Field(max_length=1000)]
HandoffStatus = Literal["pending", "in_transit", "received"]
HandoffKind = Literal["requisition", "operation_transfer", "warehouse_in", "scrap_in"]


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
    result_type: Literal["passed", "scrap"]
    warehouse_code: CatalogCode
    entry_point_code: CatalogCode | None = None


class InternalHandoffInput(PlanContract):
    result_no: BusinessNo
    target_task_id: RowId


class HandoffActionInput(PlanContract):
    action: Literal["issue", "receive"]


class MaterialOperationData(PlanContract):
    record_kind: Literal["material_request", "material_handoff", "sales_shipment"]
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
    step_no: int | None
    process_code: str


class StockRow(PlanContract):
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
    next_after_id: int | None


class MaterialSourceRow(PlanContract):
    source_ledger_line_id: int
    quantity: int
    reserved_quantity: int
    available_quantity: int


class MaterialSourceList(PlanContract):
    data: list[MaterialSourceRow]
    next_after_id: int | None


class RequestItemRow(PlanContract):
    id: int
    line_no: int
    stock_in_warehouse_id: int
    quantity: int


class MaterialRequestRow(PlanContract):
    no: str
    warehouse_code: str
    target_task_id: int
    created_at: datetime
    handoff_no: str | None
    items: list[RequestItemRow]


class MaterialRequestEnvelope(PlanContract):
    data: MaterialRequestRow


class MaterialRequestListEnvelope(PlanContract):
    data: list[MaterialRequestRow]
    next_before_no: str | None


class HandoffLineRow(PlanContract):
    id: int
    line_no: int
    stock_id: int
    target_stock_id: int
    source_stock_in_operation_id: int | None
    source_stock_in_warehouse_id: int | None
    target_task_id: int | None
    target_warehouse_code: str | None
    target_progress_id: int
    target_step_no: int | None
    quantity: int
    request_item_id: int | None
    inspection_result_no: str | None
    result_type: str | None


class HandoffRow(PlanContract):
    no: str
    handoff_type: HandoffKind
    state: HandoffStatus
    request_no: str | None
    from_department_code: str
    to_department_code: str
    created_at: datetime
    confirmed_at: datetime | None
    received_at: datetime | None
    lines: list[HandoffLineRow]


class HandoffEnvelope(PlanContract):
    data: HandoffRow


class HandoffListEnvelope(PlanContract):
    data: list[HandoffRow]
    next_before_no: str | None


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
