"""One authorized dataset for keyset preview and bounded XLSX batches."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from decimal import Decimal

from domain.time import BUSINESS_TIMEZONE, business_iso, business_now
from sqlalchemy import Date, DateTime, String, cast, func, or_, select, tuple_

from modules.errors import DomainError
from modules.planning.common.read_paging import read_page
from modules.planning.reports.workbook import ReportColumn, ReportSheet, build_workbook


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
    descending: bool = False
    summary: bool = False


def filter_report(dataset, filters):
    """Sort the authorized facts before paging. Keep absent dates last in both directions."""
    source = dataset.query.order_by(None).subquery()
    query = select(source)
    if term := filters.keyword.strip():
        query = material_search(query, [cast(source.c[col.key], String) for col in dataset.columns], term)
    when = source.c[dataset.columns[0].key]
    if isinstance(when.type, DateTime):
        query = fact_dates(query, when, filters)
        # Leave room for timezone conversion at both ends of Python's datetime range.
        sentinel = datetime.combine(date(2, 1, 1) if filters.descending else date(9998, 12, 31),
                                    time.min, BUSINESS_TIMEZONE)
    else:
        when = cast(when, Date)
        if filters.date_from:
            query = query.where(when >= filters.date_from)
        if filters.date_to:
            query = query.where(when <= filters.date_to)
        sentinel = date.min if filters.descending else date.max
    query = query.add_columns(func.coalesce(when, sentinel).label("_sort_date"))
    return replace(dataset, query=query, keys=("_sort_date", *dataset.keys), descending=filters.descending, summary=True)


def _summable(dataset):
    return [col.key for col in dataset.columns if col.numeric
            and col.title not in {"单价", "时薪", "单件用量", "装配数", "期初", "期末"}]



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
    totals = {}
    if dataset.summary:
        # Only sum additive facts. A partially missing price or amount has no reliable total.
        source = query.subquery()
        keys = _summable(dataset)
        expressions = [func.sum(source.c[key]).over().label("_sum_" + key) for key in keys]
        counts = [func.count(source.c[key]).over().label("_count_" + key) for key in keys]
        query = select(source, func.count().over().label("_count"), *expressions, *counts)
    elif include_total and cursor is None:
        query = query.add_columns(func.count().over().label("_page_total"))
    rows, following = read_page(session, query, dataset.keys, cursor=cursor, limit=limit, descending=dataset.descending)
    if dataset.summary:
        total = rows[0]["_count"] if rows else 0
        if rows:
            totals = {key: _wire(rows[0]["_sum_" + key]) if rows[0]["_count_" + key] == total else None
                      for key in keys}
    elif include_total:
        if cursor is None:
            total = 0
            for row in rows:
                total = row.pop("_page_total")
        else:
            total = session.scalar(select(func.count()).select_from(dataset.query.order_by(None).subquery()))
    return {"title": dataset.title, "sums": totals,
            "columns": [{"key": col.key, "label": col.title, "numeric": col.numeric} for col in dataset.columns],
            "data": [{key: _wire(value) for key, value in row.items()} for row in _rows(session, dataset, rows)],
            "next_cursor": following, "total": int(total) if total is not None else None}


def _workbook_rows(session, dataset):
    cursor = None
    totals = dict.fromkeys(_summable(dataset), 0) if dataset.summary else {}
    while True:
        rows, following = read_page(session, dataset.query, dataset.keys, cursor=cursor, limit=500, descending=dataset.descending)
        for row in _rows(session, dataset, rows):
            for key in totals:
                if totals[key] is not None:
                    totals[key] = totals[key] + row[key] if row[key] is not None else None
            yield tuple(business_iso(value, seconds=True) if isinstance(value, datetime)
                        else "-" if dataset.summary and value is None else value for value in row.values())
        if following is None:
            if totals:
                yield ("合计", *(("-" if totals.get(col.key, 0) is None else totals.get(col.key)) for col in dataset.columns[1:]))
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
