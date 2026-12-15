from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from schemas.engineering_rebuilt import (
    Edition,
    ElementCode,
    ProductCode,
    Version,
)

PlanKind = Literal["production", "stocking"]
PlanStatus = Literal["draft", "published", "completed", "cancelled"]
PlanAction = Literal["publish", "withdraw", "cancel", "complete"]
PlanNumber = Annotated[str, Field(min_length=1, max_length=200)]
RowId = Annotated[int, Field(strict=True, gt=0, le=9_223_372_036_854_775_807)]
Quantity = Annotated[int, Field(strict=True, gt=0, le=9_007_199_254_740_991)]
Note = Annotated[str, Field(max_length=1000)]


class PlanContract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EditionSelection(PlanContract):
    product_code: ProductCode
    version: Version
    edition: Edition


class PlanItemInput(EditionSelection):
    quantity: Quantity


class ProductionItemInput(PlanItemInput):
    order_item_id: RowId


class StockingFinishedItemInput(PlanItemInput):
    item_kind: Literal["finished"]


class StockingPartItemInput(PlanItemInput):
    item_kind: Literal["part"]
    part_code: ProductCode
    first_node_code: ElementCode
    entry_node_code: ElementCode | None = None
    qc_node_code: ElementCode | None = None


StockingItemInput = Annotated[StockingFinishedItemInput | StockingPartItemInput, Field(discriminator="item_kind")]


class RevisionInput(PlanContract):
    expected_revision: int = Field(strict=True, gt=0, le=2_147_483_647)


class ProductionPlanCreate(PlanContract):
    no: Annotated[str, Field(max_length=200)] = ""
    order_no: PlanNumber
    note: Note = ""
    items: list[ProductionItemInput] = Field(min_length=1, max_length=200)


class StockingPlanCreate(PlanContract):
    no: Annotated[str, Field(max_length=200)] = ""
    note: Note = ""
    items: list[StockingItemInput] = Field(min_length=1, max_length=200)


class ProductionPlanUpdate(RevisionInput):
    note: Note = ""
    items: list[ProductionItemInput] = Field(min_length=1, max_length=200)


class StockingPlanUpdate(RevisionInput):
    note: Note = ""
    items: list[StockingItemInput] = Field(min_length=1, max_length=200)


class PlanStateChange(RevisionInput):
    action: PlanAction


class PlanFreezeChange(RevisionInput):
    frozen: bool = Field(strict=True)


class ScheduleChange(RevisionInput):
    due_date: date | None


class ProcessingRouteChoice(RevisionInput):
    processing_route_id: RowId | None


class PlanItemData(PlanItemInput):
    id: int
    completed_quantity: int


class ProductionItemData(PlanItemData):
    order_item_id: int
    frozen: bool


class StockingItemData(PlanItemData):
    item_kind: Literal["finished", "part"]
    part_code: str | None
    route_id: int
    first_node_code: str | None
    entry_point_code: str | None
    entry_node_code: str | None
    qc_node_code: ElementCode | None


class PlanData(PlanContract):
    no: str
    status: PlanStatus
    note: str
    revision: int
    created_by: int
    created_at: datetime
    published_by: int | None
    published_at: datetime | None
    completed_by: int | None
    completed_at: datetime | None
    cancelled_by: int | None
    cancelled_at: datetime | None


class ProductionPlanData(PlanData):
    kind: Literal["production"]
    order_no: str
    items: list[ProductionItemData]


class StockingPlanData(PlanData):
    kind: Literal["stocking"]
    items: list[StockingItemData]


PlanRecord = Annotated[ProductionPlanData | StockingPlanData, Field(discriminator="kind")]


class PlanEnvelope(PlanContract):
    data: PlanRecord


class PlanListEnvelope(PlanContract):
    data: list[PlanRecord]
    next_before_no: str | None


class OrderPlanLink(EditionSelection):
    order_no: str
    plan_no: str
    status: PlanStatus
    item_id: int
    order_item_id: int


class OrderPlanLinkEnvelope(PlanContract):
    data: list[OrderPlanLink]


class TaskFlowCounts(PlanContract):
    received_quantity: int
    issued_quantity: int
    accepted_output_quantity: int


class TaskMaterialFlow(TaskFlowCounts):
    item_code: str


class TaskMetrics(PlanContract):
    assigned_quantity: int
    repair_quantity: int
    processing_quantity: int
    sent_quantity: int
    inspection_received_quantity: int
    result_quantity: int
    recheck_quantity: int
    passed_quantity: int
    repair_result_quantity: int
    scrap_quantity: int
    lost_quantity: int
    completed_quantity: int


class OperationTaskData(EditionSelection):
    id: int
    plan_type: PlanKind
    plan_id: int
    plan_no: str
    order_no: str | None
    route_id: int
    node_code: str | None
    preparation_qc_node_code: str | None
    operation_node_code: str
    department_code: str
    item_kind: str
    item_code: str
    product_name: str
    item_name: str
    task_quantity: int
    due_date: date | None
    processing_route_id: int | None
    plan_revision: int
    status: PlanStatus
    frozen: bool
    metrics: TaskMetrics
    material_flows: list[TaskMaterialFlow]


class OperationTaskListEnvelope(PlanContract):
    data: list[OperationTaskData]
    next_after_id: int | None


class ScheduledTaskData(PlanContract):
    id: int
    node_code: str | None
    preparation_qc_node_code: str | None
    operation_node_code: str
    department_code: str
    item_kind: str
    item_code: str
    task_quantity: int
    due_date: date | None
    processing_route_id: int | None


class ScheduleData(PlanContract):
    plan_type: PlanKind
    plan_no: str
    plan_id: int
    revision: int
    tasks: list[ScheduledTaskData]


class ScheduleEnvelope(PlanContract):
    data: ScheduleData


class FormalPreparationEntryData(PlanContract):
    entry_node_code: str
    qc_node_code: str
    operation_node_code: str


class PreparationOptionData(PlanContract):
    first_node_code: str
    operation_node_code: str
    department_code: str
    entry_points: list[FormalPreparationEntryData]


class PreparationOptionsEnvelope(PlanContract):
    data: list[PreparationOptionData]


class ProcessingStepData(PlanContract):
    step_no: int
    process_code: str
    unit_price: Decimal | None


class ProcessingRouteData(PlanContract):
    id: int
    route_version: str
    scope_kind: Literal["department", "group", "workshop"]
    scope_code: str
    steps: list[ProcessingStepData]


class ProcessingRoutesEnvelope(PlanContract):
    data: list[ProcessingRouteData]
    processing_route_id: int | None
    plan_revision: int
