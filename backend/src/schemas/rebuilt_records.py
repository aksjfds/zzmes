from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from schemas.rebuilt_materials import MaterialDocumentKind
from schemas.rebuilt_operations import LedgerKind, OperationSummary, RecordKind
from schemas.rebuilt_plans import PlanContract, PlanKind

TextFilter = Annotated[str, Field(min_length=1, max_length=200)]
Cursor = Annotated[str, Field(min_length=1, max_length=4096)]
DocumentKind = RecordKind
DocumentPurpose = Literal["read", "print", "scan"]


class OperationFeedFilters(PlanContract):
    keyword: TextFilter | None = None
    actor_name: TextFilter | None = None
    move_type: MaterialDocumentKind | None = None
    handoff_only: bool = False
    page_number: int | None = Field(None, ge=1, le=100_000_000)
    department_code: TextFilter | None = None
    task_id: int | None = Field(default=None, gt=0, le=9_223_372_036_854_775_807)
    plan_type: PlanKind | None = None
    plan_no: TextFilter | None = None
    product_code: TextFilter | None = None
    record_kind: LedgerKind | None = None
    record_no: TextFilter | None = None
    action_kind: TextFilter | None = None
    date_from: date | None = None
    date_to: date | None = None
    cursor: Cursor | None = None
    limit: int = Field(50, ge=1, le=200)

    @model_validator(mode="after")
    def check_filters(self):
        if self.plan_no and not self.plan_type:
            raise ValueError("按计划号查询须指定计划类型")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("开始日期不能晚于结束日期")
        return self


class OperationMaterial(PlanContract):
    plan_no: str | None
    product_code: str
    version: str
    edition: str
    product_name: str | None
    item_code: str
    item_name: str | None
    quantity: int | None


class OperationListRow(OperationSummary):
    routes: list[str]
    materials: list[OperationMaterial]
    quantity: int | None
    move_type: str | None
    can_reverse: bool = False


class DepartmentOperationEnvelope(PlanContract):
    data: list[OperationListRow]
    total: int | None = None
    next_cursor: str | None


TodoAction = Literal["submit_assignment", "submit_repair", "receive_inspection", "assign_inspection", "record_inspection_result",
                     "receive_handoff", "receive_result_transfer", "open_requisition", "open_passed_handoff",
                     "open_repair_transfer", "open_scrap_handoff", "create_repair", "confirm_sale",
                     "review_operation_transfer"]


class WorkbenchTodo(PlanContract):
    action: TodoAction
    record_kind: RecordKind
    record_no: str
    quantity: int
    occurred_at: datetime
    task_id: int | None


class WorkbenchTodoEnvelope(PlanContract):
    data: list[WorkbenchTodo]
    total: int | None = None
    next_cursor: str | None


class BusinessDocument(PlanContract):
    kind: RecordKind
    no: str
    header: dict[str, Any]
    sections: dict[str, list[dict[str, Any]]]
    context: dict[str, Any]
    events: list[OperationSummary]


class BusinessDocumentEnvelope(PlanContract):
    data: BusinessDocument
