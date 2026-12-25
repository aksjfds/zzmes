from datetime import date
from typing import Literal

from pydantic import Field

from schemas.customer_orders import OrderStatus
from schemas.rebuilt_materials import CompletedProcessRow, TransferOption
from schemas.rebuilt_plans import (
    PlanContract,
    Quantity,
    PlanData,
    PlanKind,
    ProductionItemData,
    ProductionPlanData,
    ScheduledTaskData,
    TaskMaterialFlow,
    TaskMetrics,
)
from schemas.rebuilt_records import Cursor

ProgressState = Literal["published", "completed"]
LocationType = Literal["operation", "warehouse", "document"]


class ProgressFilters(PlanContract):
    page_number: int | None = Field(None, ge=1, le=100_000_000)
    plan_type: PlanKind = "production"
    plan_no: str | None = Field(None, min_length=1, max_length=200)
    order_no: str | None = Field(None, min_length=1, max_length=200)
    item_id: int | None = Field(None, gt=0, le=9_223_372_036_854_775_807)
    status: ProgressState | None = None
    before_no: str | None = Field(None, min_length=1, max_length=200)
    limit: int = Field(20, ge=1, le=50)


class OrderProgressFilters(PlanContract):
    page_number: int | None = Field(None, ge=1, le=100_000_000)
    order_no: str | None = Field(None, min_length=1, max_length=200)
    before_no: str | None = Field(None, min_length=1, max_length=200)
    limit: int = Field(20, ge=1, le=50)


class CurrentMaterialFilters(PlanContract):
    page_number: int | None = Field(None, ge=1, le=100_000_000)
    location_type: LocationType = "operation"
    qc_result: Literal["passed", "scrap"] | None = None
    task_id: int | None = Field(None, gt=0, le=9_223_372_036_854_775_807)
    warehouse_code: str | None = Field(None, min_length=1, max_length=100)
    cursor: Cursor | None = None
    limit: int = Field(50, ge=1, le=200)


class BoardFilters(PlanContract):
    before_no: str | None = Field(None, min_length=1, max_length=200)
    plan_no: str | None = Field(None, min_length=1, max_length=200)
    order_no: str | None = Field(None, min_length=1, max_length=200)
    page: int = Field(1, ge=1, le=100_000_000)


class BoardMaterial(PlanContract):
    item_code: str
    item_name: str


class BoardItem(ProductionItemData):
    product_name: str
    order_quantity: int
    materials: list[BoardMaterial]


class BoardPlan(ProductionPlanData):
    customer_name: str
    items: list[BoardItem]


class BoardEnvelope(PlanContract):
    data: list[BoardPlan]
    total: int


class ProgressEntry(PlanContract):
    code: str
    finished: bool
    downstream_task_ids: list[int]


class ProgressTask(ScheduledTaskData):
    route_id: int
    entries: list[ProgressEntry] = Field(default_factory=list)
    item_name: str
    downstream_task_ids: list[int] = Field(default_factory=list)
    metrics: TaskMetrics
    material_flows: list[TaskMaterialFlow]


class ProgressReceipt(PlanContract):
    source_task_id: int
    qc_task_id: int | None
    entry_point_code: str
    warehouse_code: str
    source_item_code: str
    target_item_code: str
    quantity: int


class ProgressItem(PlanContract):
    source_plan_item_id: int | None = None
    id: int
    product_code: str
    version: str
    edition: str
    quantity: int
    completed_quantity: int
    order_item_id: int | None = None
    frozen: bool = False
    item_kind: Literal["finished", "part"] = "finished"
    part_code: str | None = None
    route_id: int | None = None
    first_node_code: str | None = None
    entry_point_code: str | None = None
    entry_node_code: str | None = None
    qc_node_code: str | None = None
    tasks: list[ProgressTask]
    warehouse_receipts: list[ProgressReceipt]


class ProgressPlan(PlanData):
    source_plan_no: str | None = None
    has_supplements: bool = False
    order_status: OrderStatus | None = None
    kind: PlanKind
    order_no: str | None = None
    items: list[ProgressItem]


class ProductionProgressEnvelope(PlanContract):
    data: list[ProgressPlan]
    total: int | None = None
    next_before_no: str | None


class ProgressOrderLine(PlanContract):
    source_plan_nos: dict[str, str] = Field(default_factory=dict)
    plan_quantities: dict[str, int]
    order_line_no: int
    customer_product_code: str
    quantity: int
    delivered_quantity: int
    plan_nos: list[str]
    planned_quantity: int
    completed_quantity: int


class ProgressOrder(PlanContract):
    lines: list[ProgressOrderLine]
    order_no: str
    customer_code: str
    customer_name: str
    order_date: date
    delivery_date: date
    status: OrderStatus
    closed_at: str | None
    plan_count: int
    plan_nos: list[str]
    planned_quantity: int
    completed_quantity: int


class OrderProgressEnvelope(PlanContract):
    data: list[ProgressOrder]
    total: int | None = None
    next_before_no: str | None


class MaterialProcess(CompletedProcessRow):
    process_name: str


class CurrentMaterial(PlanContract):
    frozen: bool = False
    product_name: str
    upstream: list[str]
    downstream: list[str]
    transfer_quantity: int
    transfer_targets: list[TransferOption]
    scrap_result_nos: list[str] = Field(default_factory=list)
    scrap_quantity: int = 0
    id: int
    location_type: LocationType
    stock_id: int
    product_code: str
    version: str
    edition: str
    item_code: str
    item_name: str
    progress_id: int
    quality_status: str
    quantity: int
    entry_point_code: str | None
    process_task_id: int | None
    completed_operations: list[str]
    completed_operation_names: list[str] = Field(default_factory=list)
    can_freeze_transfer: bool = False
    completed_processes: list[MaterialProcess]
    operation_node_code: str | None
    document_type: str | None
    document_sent: bool | None
    warehouse_code: str | None
    department_code: str | None
    task_id: int | None
    source_task_id: int | None
    target_task_id: int | None
    source_warehouse_code: str | None
    target_warehouse_code: str | None
    source_warehouse_name: str | None = None
    target_warehouse_name: str | None = None
    processing_worker_code: str | None
    inspection_worker_code: str | None
    work_status: str | None
    document_no: str | None
    plan_type: PlanKind | None
    plan_id: int | None
    plan_no: str | None
    order_no: str | None
    plan_status: str | None
    source_department_code: str | None
    target_department_code: str | None
    target_stock_id: int | None


class CurrentMaterialEnvelope(PlanContract):
    data: list[CurrentMaterial]
    total: int | None = None
    next_cursor: str | None


class StockSummary(PlanContract):
    product_name: str
    id: int
    product_code: str
    version: str
    edition: str
    item_code: str
    item_name: str
    quantity: int


class StockSummaryEnvelope(PlanContract):
    data: list[StockSummary]
    total: int | None = None
    next_cursor: str | None
