"""Read-only regression checks for department reports on a stable development database."""

from decimal import Decimal
from unittest import TestCase, main
from xml.etree import ElementTree
from zipfile import ZipFile

from sqlalchemy import event

from application.reports import department_report
from core.database import engine
from domain import permissions as p
from domain.errors import DomainViolation
from domain.operation_actor import OperationActor
from domain.production_scope import ProductionScope
from modules.errors import DomainError
from modules.identity.permissions import defaults
from schemas.reports import DepartmentReportQuery, ReportPage


def read_only(connection):
    connection.exec_driver_sql("SET TRANSACTION READ ONLY")


def actor(dept, grants, scope=None):
    if scope is None and dept not in p.MANAGEMENT_ROLES:
        scope = dept
    return OperationActor(1, p.MANAGEMENT_ROLES.get(dept, "production"), scope, frozenset(grants))


def cases():
    for kind, (_, departments, _) in p.REPORT_CATALOG.items():
        for dept in sorted(departments):
            yield dept, kind, p.REPORT_PERMISSIONS[kind]
    for kind in sorted(p.PMC_REPORTS):
        yield "pmc", kind, (p.PLAN_REPORT_VIEW, p.PLAN_REPORT)


def fetch(user, dept, kind, export=False, **options):
    query = DepartmentReportQuery(report_type=kind, **options)
    return department_report(dept, query, actor=user, export=export)


class DepartmentReports(TestCase):
    @classmethod
    def setUpClass(cls):
        event.listen(engine, "begin", read_only)
        cls.addClassCleanup(event.remove, engine, "begin", read_only)

    def denied(self, *args):
        with self.assertRaises((DomainError, DomainViolation)) as error:
            fetch(*args)
        self.assertEqual(error.exception.status_code, 403)

    def test_access(self):
        pmc = actor("pmc", (p.PLAN_REPORT_VIEW, p.PLAN_REPORT))
        for dept, kind, grants in cases():
            with self.subTest(dept=dept, kind=kind):
                self.assertFalse(any(key.startswith("report:") for key in defaults(dept)))
                other = "business" if dept != "business" else "assembly"
                for export in (False, True):
                    self.denied(actor(dept, [grants[0 if export else 1]]), dept, kind, export)
                    self.denied(actor(other, grants), dept, kind, export)
                    if kind in p.PAY_REPORTS or dept == "business":
                        self.denied(pmc, dept, kind, export)
                if dept not in ("business", "pmc"):
                    empty = ProductionScope(dept, (), (), () if dept == "warehouse" else None)
                    self.assertFalse(fetch(actor(dept, grants, empty), dept, kind)["data"])
                    if kind not in p.PAY_REPORTS:
                        fetch(pmc, dept, kind)

    def test_pages_and_workbooks(self):
        for dept, kind, grants in cases():
            with self.subTest(dept=dept, kind=kind):
                user = actor(dept, grants)
                summary = None
                for descending in (False, True):
                    dates, count, cursor = [], 0, None
                    while True:
                        page = ReportPage.model_validate(fetch(
                            user, dept, kind, limit=40, cursor=cursor, descending=descending))
                        if summary is None:
                            summary = page.sums
                        self.assertEqual(page.sums, summary)
                        dates.extend(row[page.columns[0].key] for row in page.data if row[page.columns[0].key])
                        count += len(page.data)
                        self.assertLessEqual(count, page.total)
                        cursor = page.next_cursor
                        if not cursor:
                            break
                        self.assertTrue(page.data)
                    self.assertEqual(count, page.total)
                    self.assertEqual(dates, sorted(dates, reverse=descending))
                if count:
                    stream, _ = fetch(user, dept, kind, True)
                    with stream, ZipFile(stream) as archive:
                        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
                    if summary:
                        cells = sheet.findall(".//{*}row")[-1].findall("{*}c")
                        self.assertEqual("".join(cells[0].itertext()), "合计")
                        for column, cell in zip(page.columns, cells, strict=True):
                            if column.key in summary:
                                value = "".join(cell.itertext())
                                expected = summary[column.key]
                                if expected is None:
                                    self.assertEqual(value, "-")
                                else:
                                    self.assertEqual(Decimal(value), Decimal(str(expected)))


if __name__ == "__main__":
    main()
