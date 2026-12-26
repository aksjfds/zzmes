from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field

from schemas.plans import PlanContract, Quantity, RowId
from schemas.workshop_catalog import RebuiltWorkerRecord

CatalogCode = Annotated[str, Field(min_length=1, max_length=100)]
ResultQuantity = Annotated[int, Field(strict=True, ge=0, le=9_007_199_254_740_991)]
WorkHours = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4, allow_inf_nan=False)]


class DispatchWorker(RebuiltWorkerRecord):
    pending_count: int


class DispatchWorkerList(PlanContract):
    data: list[DispatchWorker]
    total: int | None
    next_cursor: str | None


class InspectionTargetRow(PlanContract):
    qc_task_id: int
    inspection_type: Literal["process", "main", "freeze"]
    qc_node_code: str
    workshop_code: str


class RepairReceipt(PlanContract):
    result_no: str
    quantity: Quantity


class StampReceipt(RepairReceipt):
    qc_node_code: str


class ProcessRepair(RepairReceipt):
    process_name: str
    process_workshop: str | None


class ActiveRepair(PlanContract):
    can_record: bool
    no: str
    kind: Literal["repair"]
    repair_mode: Literal["main", "process", "direct"]
    quantity: Quantity
    pay_type: Literal["piece", "time"]
    process_name: str
    worker_name: str
    processing_record_no: str | None
    inspection_no: str | None
    inspection_sent: bool
    inspection_targets: list[InspectionTargetRow] | None = None


class DispatchComponent(PlanContract):
    item_code: str
    item_name: str
    unit_usage: int
    quantity: int
    available: int


class DispatchMaterial(PlanContract):
    components: list[DispatchComponent] = Field(default_factory=list)
    dispatchable_quantity: int
    inspectable_quantity: int
    has_executions: bool
    active_repair: ActiveRepair | None = None
    process_repairs: list[ProcessRepair]
    product_name: str
    finishing_code: str
    version: str
    stamp_returns: list[StampReceipt]
    row_key: str
    completed_processes: list[str]
    remaining_processes: list[str]
    process_names: dict[str, str]
    main_targets: list[InspectionTargetRow]
    main_repair_results: list[str]
    main_repair_quantities: dict[str, Quantity]
    worker_name: str | None
    id: int
    task_id: int
    operation_node_code: str
    plan_no: str
    product_code: str
    item_code: str
    item_name: str
    work_status: str
    quality_status: str
    quantity: int
    status: Literal["published", "completed"]
    frozen: bool
    dispatch_ready: bool
    selectable: bool


class DispatchMaterialList(PlanContract):
    data: list[DispatchMaterial]
    total: int | None
    next_cursor: str | None


class DispatchExecution(PlanContract):
    can_record: bool
    process_workshop: str | None
    inspection_targets: list[InspectionTargetRow] | None = None
    repair_quantity: Quantity | None = None
    inspection_sent: bool
    can_repair: bool
    repair_mode: Literal["main", "process", "direct"] | None
    kind: Literal["assignment", "repair"]
    no: str
    task_id: int
    operation_node_code: str
    plan_no: str
    item_code: str
    item_name: str
    worker_name: str
    process_name: str
    pay_type: Literal["piece", "time"]
    quantity: int
    created_at: str
    processing_record_no: str | None
    inspection_no: str | None
    inspection_result_no: str | None


class DispatchExecutionList(PlanContract):
    data: list[DispatchExecution]
    total: int | None
    next_cursor: str | None


class MaterialInput(PlanContract):
    stock_in_operation_id: RowId
    quantity: Quantity


class StampInput(PlanContract):
    task_id: RowId
    quantity: Quantity


class StampReinspection(PlanContract):
    quantity: Quantity


class StampOutput(StampInput):
    qc_task_id: RowId


class CreateAssignmentInput(PlanContract):
    task_id: RowId
    process_code: CatalogCode
    worker_code: CatalogCode
    quantity: Quantity
    materials: list[MaterialInput] = Field(min_length=1, max_length=1000)


class ExtraRepairItem(PlanContract):
    stock_id: RowId
    quantity: Quantity


class CreateRepairInput(PlanContract):
    process_code: CatalogCode | None = None
    worker_code: CatalogCode
    quantity: Quantity
    extra_items: list[ExtraRepairItem] = Field(default_factory=list, max_length=1000)


class FreezeTransferInput(PlanContract):
    task_id: RowId
    balance_id: RowId
    quantity: Quantity
    qc_node_code: CatalogCode


class MainInspectionInput(PlanContract):
    task_id: RowId
    qc_task_id: RowId
    balance_id: RowId
    quantity: Quantity


class InspectionSendInput(PlanContract):
    qc_node_code: CatalogCode | None = None
    qc_task_id: RowId | None = None
    actual_work_hours: WorkHours | None = None


class QualityAssignmentInput(PlanContract):
    inspector_worker_code: CatalogCode


class QualityResultInput(PlanContract):
    passed_quantity: ResultQuantity
    repair_quantity: ResultQuantity
    scrap_quantity: ResultQuantity
    lost_quantity: ResultQuantity


class DirectResultInput(QualityResultInput):
    actual_work_hours: WorkHours | None = None


class ResultTransferInput(PlanContract):
    """The server includes all remaining eligible results on one ticket."""


class WorkshopMutationData(PlanContract):
    record_kind: str
    record_no: str
    task_id: int
    quantity: int


class WorkshopMutationEnvelope(PlanContract):
    data: WorkshopMutationData


class ExecutionRow(PlanContract):
    no: str
    task_id: int
    process_code: str
    worker_code: str
    pay_type: Literal["piece", "time"]
    quantity: int
    created_at: str
    processing_record_no: str | None
    inspection_no: str | None
    inspection_result_no: str | None


class AssignmentRow(ExecutionRow):
    output_stock_id: int


class AssignmentList(PlanContract):
    data: list[AssignmentRow]
    total: int | None = None
    next_before_no: str | None


class RepairRow(ExecutionRow):
    assignment_no: str | None
    source_inspection_result_no: str


class RepairList(PlanContract):
    data: list[RepairRow]
    total: int | None = None
    next_before_no: str | None


class InspectionRow(PlanContract):
    passed_next_step: str | None = None
    repair_next_step: str | None = None
    source_operation: str
    plan_no: str
    frozen: bool
    product_name: str
    product_code: str
    finishing_code: str
    version: str
    submitted_quantity: int
    is_reinspection: bool
    inspector_name: str | None
    scrap_transferred: bool
    item_code: str
    item_name: str
    no: str
    processing_record_no: str | None
    assignment_no: str | None
    repair_no: str | None
    qc_task_id: int
    inspection_type: Literal["process", "main", "freeze"]
    qc_node_code: str
    inspection_workshop_code: str
    quantity: int
    created_at: str
    received_at: str | None
    quality_assignment_no: str | None
    inspection_result_no: str | None
    passed_transferred: bool
    repair_transferred: bool
    passed_quantity: int | None
    repair_quantity: int | None
    scrap_quantity: int | None
    lost_quantity: int | None


class InspectionList(PlanContract):
    data: list[InspectionRow]
    total: int | None = None
    next_before_no: str | None


class QualityAssignmentRow(PlanContract):
    no: str
    inspection_no: str
    inspector_worker_code: str
    quantity: int
    created_at: str
    inspection_result_no: str | None


class QualityAssignmentList(PlanContract):
    data: list[QualityAssignmentRow]
    next_before_no: str | None


class SourceRow(PlanContract):
    stock_in_operation_id: int
    source_ledger_line_id: int | None = None
    stock_id: int
    item_code: str
    progress_id: int
    quantity: int


class OutsourceProcessOption(PlanContract):
    code: str
    name: str


class SourceList(PlanContract):
    outsource_process: OutsourceProcessOption | None = None
    data: list[SourceRow]
    next_cursor: int | None = None
    converts_components: bool = False


class ReplacementOption(PlanContract):
    stock_id: RowId
    item_code: str
    item_name: str
    available_quantity: Quantity
    unit_usage: Quantity


class RepairSourceList(SourceList):
    replacement_options: list[ReplacementOption]
    original_process_group_code: str | None
    original_worker_code: str | None
    original_worker_name: str | None
    original_process_name: str | None


class InspectionDestinationEnvelope(PlanContract):
    data: list[InspectionTargetRow]


class ResultOutputRow(PlanContract):
    result_type: str
    ledger_line_id: int
    stock_in_operation_id: int
    progress_id: int
    quantity: int


class ResultDetail(PlanContract):
    created_at: str
    worker_name: str | None
    process_name: str | None
    inspector_name: str | None
    inspection_no: str | None
    inspection_type: Literal["main", "process", "freeze"] | None
    qc_node_code: str | None
    is_reinspection: bool
    submitted_quantity: int | None
    received_quantity: int | None
    no: str
    assignment_no: str | None
    repair_no: str | None
    processing_record_no: str | None
    quality_assignment_no: str | None
    passed_quantity: int
    repair_quantity: int
    scrap_quantity: int
    lost_quantity: int
    actual_work_hours: Decimal | None
    outputs: list[ResultOutputRow]


class ResultEnvelope(PlanContract):
    data: ResultDetail


class ResultTransferRow(PlanContract):
    no: str
    move_type: str
    from_department_code: str
    to_department_code: str
    task_id: int
    assignment_no: str | None
    repair_no: str | None
    inspection_result_no: str
    result_type: str
    quantity: int
    created_at: str
    received_at: str | None


class ResultTransferList(PlanContract):
    data: list[ResultTransferRow]
    total: int | None = None
    next_before_no: str | None
