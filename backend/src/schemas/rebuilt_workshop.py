from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field

from schemas.rebuilt_plans import PlanContract, Quantity, RowId

CatalogCode = Annotated[str, Field(min_length=1, max_length=100)]
StepNumber = Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)]
ResultQuantity = Annotated[int, Field(strict=True, ge=0, le=9_007_199_254_740_991)]
WorkHours = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4, allow_inf_nan=False)]


class SourceSelection(PlanContract):
    stock_in_operation_id: RowId
    source_ledger_line_id: RowId
    quantity: Quantity


class CreateAssignmentInput(PlanContract):
    task_id: RowId
    step_no: StepNumber | None = None
    process_code: CatalogCode
    worker_code: CatalogCode
    quantity: Quantity
    sources: list[SourceSelection] = Field(min_length=1, max_length=1000)


class ExtraRepairItem(PlanContract):
    stock_id: RowId
    quantity: Quantity


class CreateRepairInput(PlanContract):
    worker_code: CatalogCode
    sources: list[SourceSelection] = Field(min_length=1, max_length=1000)
    extra_items: list[ExtraRepairItem] = Field(default_factory=list, max_length=1000)


class InspectionSendInput(PlanContract):
    qc_task_id: RowId | None = None
    actual_work_hours: WorkHours | None = None


class WholeReceiptInput(PlanContract):
    pass


class QualityAssignmentInput(PlanContract):
    inspector_worker_code: CatalogCode


class ResultAllocation(PlanContract):
    source_ledger_line_id: RowId
    passed_quantity: ResultQuantity
    repair_quantity: ResultQuantity
    scrap_quantity: ResultQuantity
    lost_quantity: ResultQuantity


class QualityResultInput(PlanContract):
    passed_quantity: ResultQuantity
    repair_quantity: ResultQuantity
    scrap_quantity: ResultQuantity
    lost_quantity: ResultQuantity
    allocations: list[ResultAllocation] = Field(default_factory=list, max_length=1000)


class DirectResultInput(QualityResultInput):
    actual_work_hours: WorkHours | None = None


class ResultTransferInput(PlanContract):
    result_type: Literal["passed", "repair"]


class WorkshopMutationData(PlanContract):
    record_kind: str
    record_no: str
    task_id: int
    quantity: int


class WorkshopMutationEnvelope(PlanContract):
    data: WorkshopMutationData


class AssignmentRow(PlanContract):
    no: str
    task_id: int
    process_code: str
    step_no: int | None
    worker_code: str
    output_stock_id: int
    quantity: int
    created_at: str


class AssignmentList(PlanContract):
    data: list[AssignmentRow]
    next_before_no: str | None


class RepairRow(PlanContract):
    no: str
    assignment_no: str
    task_id: int
    source_inspection_result_no: str
    process_code: str
    step_no: int | None
    worker_code: str
    quantity: int
    created_at: str


class RepairList(PlanContract):
    data: list[RepairRow]
    next_before_no: str | None


class InspectionRow(PlanContract):
    no: str
    processing_record_no: str
    assignment_no: str
    repair_no: str | None
    qc_task_id: int
    qc_step_no: int | None
    qc_node_code: str
    inspection_workshop_code: str
    handoff_no: str
    quantity: int
    created_at: str
    received_at: str | None
    quality_assignment_no: str | None
    inspection_result_no: str | None
    passed_quantity: int | None
    repair_quantity: int | None
    scrap_quantity: int | None
    lost_quantity: int | None


class InspectionList(PlanContract):
    data: list[InspectionRow]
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
    source_ledger_line_id: int
    stock_id: int
    item_code: str
    progress_id: int
    quantity: int
    reserved_quantity: int
    available_quantity: int


class SourceList(PlanContract):
    data: list[SourceRow]
    next_cursor: int | None = None
    converts_components: bool = False


class InspectionTargetRow(PlanContract):
    qc_task_id: int
    qc_step_no: int | None
    qc_node_code: str
    workshop_code: str


class InspectionDestinationEnvelope(PlanContract):
    data: list[InspectionTargetRow]


class ResultOutputRow(PlanContract):
    result_type: str
    ledger_line_id: int
    stock_in_operation_id: int
    progress_id: int
    quantity: int


class ResultDetail(PlanContract):
    no: str
    assignment_no: str
    repair_no: str | None
    processing_record_no: str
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
    handoff_type: str
    from_department_code: str
    to_department_code: str
    task_id: int
    assignment_no: str
    repair_no: str | None
    inspection_result_no: str
    result_type: str
    quantity: int
    created_at: str
    received_at: str | None


class ResultTransferList(PlanContract):
    data: list[ResultTransferRow]
    next_before_no: str | None
