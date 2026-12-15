from datetime import datetime
from typing import Literal

from schemas.rebuilt_plans import PlanContract

RecordKind = Literal["production_plan", "stocking_plan", "assignment", "repair", "processing_record", "inspection",
                     "quality_assignment", "inspection_result", "material_request", "material_handoff", "sales_shipment"]


class OperationSummary(PlanContract):
    no: str
    action_kind: str
    record_kind: RecordKind
    record_no: str
    department_code: str | None
    actor_id: int
    actor_name: str | None = None
    operated_at: datetime


class OperationLine(PlanContract):
    id: int
    ledger_no: str
    line_no: int
    stock_in_operation_id: int | None
    stock_in_warehouse_id: int | None
    stock_in_transit_id: int | None
    reservation_id: int | None
    order_item_id: int | None
    quantity_delta: int
    reserved_quantity_delta: int
    delivered_quantity_delta: int
    source_edge_count: int
    produced_from_edge_count: int


class OperationDetail(OperationSummary):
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
