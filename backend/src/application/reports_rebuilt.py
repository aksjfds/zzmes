from modules.planning import api
from schemas.rebuilt_reports import ProductionReportFilters

from database import SessionLocal


def _render(session, dataset, filters, export):
    return api.report_workbook(session, dataset) if export else api.report_page(
        session, dataset, cursor=filters.cursor, limit=filters.limit, include_total=filters.include_total,
    )


def department_report(department, filters, *, actor, export):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        dataset = api.department_report_dataset(session, actor, department, filters, export=export)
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
