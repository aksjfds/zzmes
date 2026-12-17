from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from schemas.rebuilt_plans import PlanContract, PlanKind

ProductionDepartment = Literal["stamp", "machining", "polishing", "assembly", "qc", "outsource", "purchase", "warehouse"]
BusinessNo = Annotated[str, Field(min_length=1, max_length=200)]
OperationNo = Annotated[str, Field(min_length=1, max_length=50)]


class ArrangementFilters(PlanContract):
    page_number: int | None = Field(None, ge=1, le=100_000_000)
    kind: PlanKind | None = None
    plan_no: BusinessNo | None = None
    order_no: BusinessNo | None = None
    operation_node_code: OperationNo | None = None
    status: Literal["published", "completed"] | None = None
    keyword: str = Field("", max_length=200)
    due_from: date | None = None
    due_to: date | None = None
    after_id: int = Field(0, ge=0, le=9_223_372_036_854_775_807)
    limit: int = Field(50, ge=1, le=200)
