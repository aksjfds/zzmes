from datetime import date
from typing import Literal

from pydantic import Field

from schemas.rebuilt_materials import CompletedProcessRow
from schemas.rebuilt_plans import (
    PlanContract,
    PlanData,
    PlanKind,
    ScheduledTaskData,
    TaskMaterialFlow,
    TaskMetrics,
)
from schemas.rebuilt_records import Cursor

ProgressState = Literal["published", "completed"]
LocationType = Literal["operation", "warehouse", "transit"]


class ProgressFilters(PlanContract):
    plan_type: PlanKind = "production"
    plan_no: str | None = Field(None, min_length=1, max_length=200)
    order_no: str | None = Field(None, min_length=1, max_length=200)
    item_id: int | None = Field(None, gt=0, le=9_223_372_036_854_775_807)
    status: ProgressState | None = None
    before_no: str | None = Field(None, min_length=1, max_length=200)
    limit: int = Field(20, ge=1, le=50)


class OrderProgressFilters(PlanContract):
    order_no: str | None = Field(None, min_length=1, max_length=200)
    before_no: str | None = Field(None, min_length=1, max_length=200)
    limit: int = Field(20, ge=1, le=50)


class CurrentMaterialFilters(PlanContract):
    location_type: LocationType = "operation"
    task_id: int | None = Field(None, gt=0, le=9_223_372_036_854_775_807)
    warehouse_code: str | None = Field(None, min_length=1, max_length=100)
    cursor: Cursor | None = None
    limit: int = Field(50, ge=1, le=200)


class ProgressTask(ScheduledTaskData):
    route_id: int
    item_name: str
    downstream_task_ids: list[int] = Field(default_factory=list)
    metrics: TaskMetrics
    material_flows: list[TaskMaterialFlow]


class ProgressReceipt(PlanContract):
    source_task_id: int
    qc_task_id: int
    entry_point_code: str
    warehouse_code: str
    source_item_code: str
    target_item_code: str
    quantity: int


class ProgressItem(PlanContract):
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
    kind: PlanKind
    order_no: str | None = None
    items: list[ProgressItem]


class ProductionProgressEnvelope(PlanContract):
    data: list[ProgressPlan]
    next_before_no: str | None


class ProgressOrder(PlanContract):
    order_no: str
    customer_code: str
    customer_name: str
    order_date: date
    delivery_date: date
    closed_at: str | None
    plan_count: int
    planned_quantity: int
    completed_quantity: int


class OrderProgressEnvelope(PlanContract):
    data: list[ProgressOrder]
    next_before_no: str | None


class CurrentMaterial(PlanContract):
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
    reserved_quantity: int
    available_quantity: int
    entry_point_code: str | None
    process_task_id: int | None
    completed_operations: list[str]
    completed_processes: list[CompletedProcessRow]
    warehouse_code: str | None
    department_code: str | None
    task_id: int | None
    source_task_id: int | None
    target_task_id: int | None
    source_warehouse_code: str | None
    target_warehouse_code: str | None
    processing_worker_code: str | None
    inspection_worker_code: str | None
    work_status: str | None
    current_step_no: int | None
    handoff_no: str | None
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
    next_cursor: str | None


class StockSummary(PlanContract):
    id: int
    product_code: str
    version: str
    edition: str
    item_code: str
    item_name: str
    quantity: int


class StockSummaryEnvelope(PlanContract):
    data: list[StockSummary]
    next_cursor: str | None
