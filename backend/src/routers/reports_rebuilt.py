from typing import Annotated

from application import reports_rebuilt as reports
from authorization import CsrfUser, CurrentUser, production_scope
from domain.operation_actor import OperationActor
from fastapi import APIRouter, Query
from schemas.rebuilt_reports import (
    DepartmentReportFilters,
    DepartmentReportQuery,
    ProductionReportChoiceFilters,
    ProductionReportFilters,
    ProductionReportQuery,
    ReportPage,
    ReportPlanChoiceList,
)

from routers.report_download import report_download

rebuilt_router = APIRouter(tags=["reports"])


def _actor(user):
    return OperationActor(
        actor_id=user["id"], actor_role=user["role"], scope=production_scope(user),
        permissions=frozenset(user["permissions"]),
        position=user["position"], worker_code=user["worker_code"],
    )


@rebuilt_router.post("/departments/{department_code}/reports/query", response_model=ReportPage)
def department_report_query(department_code: str, payload: DepartmentReportQuery, *, user: CsrfUser):
    return reports.department_report(department_code, payload, actor=_actor(user), export=False)


@rebuilt_router.post("/departments/{department_code}/reports.xlsx")
def department_report_download(department_code: str, payload: DepartmentReportFilters, *, user: CsrfUser):
    content, filename = reports.department_report(department_code, payload, actor=_actor(user), export=True)
    return report_download(content, filename, "department-report.xlsx")


@rebuilt_router.get("/production-plans/reports/plan-choices", response_model=ReportPlanChoiceList)
def production_plan_choices(filters: Annotated[ProductionReportChoiceFilters, Query()], *, user: CurrentUser):
    return reports.production_plan_choices(filters, actor=_actor(user))


@rebuilt_router.post("/production-plans/reports/query", response_model=ReportPage)
def production_report_query(payload: ProductionReportQuery, *, user: CsrfUser):
    return reports.production_report(payload, actor=_actor(user), export=False)


@rebuilt_router.post("/production-plans/reports/production.xlsx")
def production_report_download(payload: ProductionReportFilters, *, user: CsrfUser):
    content, filename = reports.production_report(payload, actor=_actor(user), export=True)
    return report_download(content, filename, "production-report.xlsx")
