"""One authorized dataset for keyset preview and bounded XLSX batches."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal

from domain.time import BUSINESS_TIMEZONE, business_iso, business_now
from sqlalchemy import func, or_, select, tuple_

from modules.errors import DomainError
from modules.planning.rebuilt_read_paging import read_page
from modules.planning.report_workbook import ReportColumn, ReportSheet, build_workbook


@dataclass(frozen=True, slots=True)
class Column:
    key: str
    title: str
    numeric: bool = False
    width: int = 20


@dataclass(frozen=True, slots=True)
class ReportData:
    title: str
    columns: tuple[Column, ...]
    query: object
    keys: tuple[str, ...]
    enrich: Callable | None = None


def plan_scope(query, kind, number, selections):
    return query.where(tuple_(kind, number).in_(
        sorted({(item.kind, item.plan_no) for item in selections}),
    )) if selections else query


def fact_dates(query, column, filters):
    if filters.date_from:
        query = query.where(column >= datetime.combine(filters.date_from, time.min, BUSINESS_TIMEZONE))
    if filters.date_to:
        query = query.where(column <= datetime.combine(filters.date_to, time.max, BUSINESS_TIMEZONE))
    return query


def material_search(query, columns, keyword):
    if keyword:
        query = query.where(or_(*(column.icontains(keyword, autoescape=True) for column in columns)))
    return query


def number(key, title):
    return Column(key, title, numeric=True, width=16)


QUALITY_COLUMNS = tuple(number(f"{kind}_quantity", title) for kind, title in (
    ("passed", "合格数"), ("repair", "返修数"), ("scrap", "报废数"), ("lost", "遗失数"),
))


def _rows(session, dataset, rows):
    if dataset.enrich and rows:
        dataset.enrich(session, rows)
    return [{column.key: row[column.key] for column in dataset.columns} for row in rows]


def _wire(value):
    if isinstance(value, datetime):
        return business_iso(value, seconds=True)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value.as_tuple().exponent >= 0 else format(value, "f")
    return value


def report_page(session, dataset, *, cursor=None, limit=50, include_total=False):
    query = dataset.query
    total = None
    if include_total and cursor is None:
        query = query.add_columns(func.count().over().label("_page_total"))
    rows, following = read_page(session, query, dataset.keys, cursor=cursor, limit=limit)
    if include_total:
        if cursor is None:
            total = 0
            for row in rows:
                total = row.pop("_page_total")
        else:
            total = session.scalar(select(func.count()).select_from(dataset.query.order_by(None).subquery()))
    return {"title": dataset.title,
            "columns": [{"key": col.key, "label": col.title, "numeric": col.numeric} for col in dataset.columns],
            "data": [{key: _wire(value) for key, value in row.items()} for row in _rows(session, dataset, rows)],
            "next_cursor": following, "total": int(total) if total is not None else None}


def _workbook_rows(session, dataset):
    cursor = None
    while True:
        rows, following = read_page(session, dataset.query, dataset.keys, cursor=cursor, limit=500)
        for row in _rows(session, dataset, rows):
            yield tuple(business_iso(value, seconds=True) if isinstance(value, datetime) else value for value in row.values())
        if following is None:
            return
        cursor = following


def report_workbook(session, dataset):
    if not session.scalar(select(dataset.query.order_by(None).exists())):
        raise DomainError("report_empty", "筛选范围内暂无可导出数据", status_code=404)
    columns = tuple(ReportColumn(column.title, column.width, "number" if column.numeric else "text")
                    for column in dataset.columns)
    content = build_workbook((ReportSheet(dataset.title, columns, _workbook_rows(session, dataset)),),
                             f"导出时间 {business_now():%Y-%m-%d %H:%M}")
    return content, f"{dataset.title}.xlsx"
