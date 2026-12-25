from datetime import date
from typing import Annotated, Literal

from pydantic import Field, model_validator

from schemas.plans import PlanContract, PlanKind, PlanNumber
from schemas.records import Cursor

DepartmentReportType = Literal[
    "orders", "shipments", "orders_progress", "production", "stocking", "department",
    "issues", "assignments", "piecework", "hourly", "repairs", "components", "outsourcing",
    "settlement", "quality", "qc_workers", "inventory", "inbound", "warehouse_issues", "purchases",
]
ProductionReportType = Literal["summary", "department"]
Search = Annotated[str, Field(max_length=200)]


class ReportPlanReference(PlanContract):
    kind: PlanKind
    plan_no: PlanNumber


class ReportSelection(PlanContract):
    plans: list[ReportPlanReference] = Field(default_factory=list, max_length=200)
    product: Search = ""


class ReportPagination(PlanContract):
    cursor: Cursor | None = None
    limit: int = Field(50, ge=1, le=200)
    include_total: bool = False


class DepartmentReportFilters(ReportSelection):
    report_type: DepartmentReportType
    operation_node_code: Search | None = None
    department_code: Search | None = None
    keyword: Search = ""
    descending: bool = True
    date_from: date | None = None
    date_to: date | None = None
    worker: Search = ""
    process: Search = ""

    @model_validator(mode="after")
    def check_dates(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("开始日期不能晚于结束日期")
        return self


class DepartmentReportQuery(DepartmentReportFilters, ReportPagination):
    pass


class ProductionReportScope(PlanContract):
    report_type: ProductionReportType = "summary"
    department_code: str | None = Field(None, min_length=1, max_length=100)
    delivery_from: date | None = None
    delivery_to: date | None = None

    @model_validator(mode="after")
    def check_scope(self):
        if (self.report_type == "department") != (self.department_code is not None):
            raise ValueError("部门表须指定部门，总表不指定部门")
        if self.delivery_from and self.delivery_to and self.delivery_from > self.delivery_to:
            raise ValueError("交货开始日期不能晚于结束日期")
        return self


class ProductionReportFilters(ReportSelection, ProductionReportScope):
    pass


class ProductionReportQuery(ProductionReportFilters, ReportPagination):
    pass


class ProductionReportChoiceFilters(ProductionReportScope):
    product: Search = ""
    plan_no: Search = ""
    cursor: Cursor | None = None
    limit: int = Field(30, ge=1, le=100)


class ReportColumn(PlanContract):
    key: str
    label: str
    numeric: bool


class ReportPage(PlanContract):
    sums: dict[str, str | int | None] = Field(default_factory=dict)
    title: str
    columns: list[ReportColumn]
    data: list[dict[str, str | int | bool | None]]
    next_cursor: str | None
    total: int | None


class ReportPlanChoiceList(PlanContract):
    data: list[ReportPlanReference]
    next_cursor: str | None
