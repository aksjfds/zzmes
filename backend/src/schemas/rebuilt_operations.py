from datetime import datetime
from typing import Literal
from pydantic import Field

from schemas.rebuilt_plans import PlanContract

RecordKind = Literal["production_plan", "stocking_plan", "assignment", "repair", "processing_record", "inspection",
                     "quality_assignment", "inspection_result", "material_request", "material_move", "sales_shipment"]
LedgerKind = RecordKind | Literal[
    "customer_order", "test_opening", "stock_adjustment", "manual_stock", "warehouse_transfer", "stamp_input", "purchase_receipt",
]


class OperationSummary(PlanContract):
    no: str
    receipt_note: str | None = None
    action_kind: str
    record_kind: LedgerKind
    record_no: str
    department_code: str | None
    actor_id: int
    actor_name: str | None = None
    operated_at: datetime
    original_ledger_no: str | None = None
    reversal_ledger_no: str | None = None
    reversal_reason: str | None = None
    reversal_blocked_reason: str | None = None


class ReversalInput(PlanContract):
    reason: str = Field(min_length=1, max_length=500)


class ReversalResult(PlanContract):
    original_ledger_no: str
    reversal_ledger_no: str


class ReversalPreview(PlanContract):
    blocked_reason: str | None
    quantity: int | None = None
    item_name: str | None = None
    process_name: str | None = None
    worker_name: str | None = None


class OperationLine(PlanContract):
    id: int
    ledger_no: str
    line_no: int
    stock_in_operation_id: int | None
    stock_in_warehouse_id: int | None
    stock_in_document_id: int | None
    receipt_item_id: int | None
    order_item_id: int | None
    quantity_delta: int
    receipt_lost_quantity: int
    delivered_quantity_delta: int
    source_edge_count: int
    produced_from_edge_count: int


class OperationFlow(PlanContract):
    item_code: str
    source_operation: str | None
    target_operation: str | None
    source_bin: str | None
    target_bin: str | None
    quantity: int


class OperationContext(PlanContract):
    purchase_no: str | None = None
    purchased: int | None = None
    received: int | None = None
    accepted: int | None = None
    returned: int | None = None
    warehouse_code: str | None = None
    warehouse_name: str | None = None
    note: str | None = None
    worker: str | None = None
    process: str | None = None
    inspector: str | None = None
    passed: int | None = None
    repair: int | None = None
    scrap: int | None = None
    lost: int | None = None
    source: str | None = None
    destination: str | None = None
    source_operation: str | None = None
    target_operation: str | None = None
    source_bin: str | None = None
    flows: list[OperationFlow] = Field(default_factory=list)
    request_no: str | None = None
    inspection_no: str | None = None
    processing_no: str | None = None
    settlement_no: str | None = None


class OperationDetail(OperationSummary):
    context: OperationContext
    lines: list[OperationLine]
    next_line_no: int | None


class OperationEnvelope(PlanContract):
    data: OperationDetail


class OperationTraceEnvelope(PlanContract):
    data: list[OperationSummary]
    next_cursor: str | None


class MaterialTraceEdge(PlanContract):
    id: int
    source_ledger_line_id: int
    consumer_ledger_line_id: int
    output_ledger_line_id: int | None
    quantity: int


class MaterialTraceEnvelope(PlanContract):
    data: list[MaterialTraceEdge]
    next_after_edge_id: int | None
