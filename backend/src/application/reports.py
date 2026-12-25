from domain import permissions as p
from modules.planning import api
from schemas.reports import ProductionReportFilters

from core.database import SessionLocal


def _render(session, dataset, filters, export):
    return api.report_workbook(session, dataset) if export else api.report_page(
        session, dataset, cursor=filters.cursor, limit=filters.limit, include_total=filters.include_total,
    )


def department_report(department, filters, *, actor, export):
    kind = filters.report_type
    p.require_report(actor, department, kind, export)
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        if department == "pmc" or kind == "orders":
            dataset = api.plan_dataset(session, actor, department, filters, export=export)
        elif department in {"business", "warehouse"}:
            dataset = api.warehouse_dataset(session, actor, department, filters, export=export)
        else:
            dataset = api.department_report_dataset(session, actor, department, filters, export=export)
        dataset = api.filter_report(dataset, filters)
        return _render(session, dataset, filters, export)


def production_report(filters, *, actor, export):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        dataset = api.production_report_dataset(actor, filters, export=export)
        return _render(session, dataset, filters, export)


def production_plan_choices(filters, *, actor):
    selection = ProductionReportFilters(**filters.model_dump(exclude={"plan_no", "cursor", "limit"}))
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.production_report_plan_choices(session, actor, selection, keyword=filters.plan_no,
                                                  cursor=filters.cursor, limit=filters.limit)
