"""Shared read-query mechanics; callers own searchable fields and sort columns."""
from modules.errors import DomainError


def search_term(filters):
    return filters.search.strip() if filters else ''


def time_ordering(filters, fields, fallback):
    if not filters or not filters.time_field:
        return fallback
    if filters.time_field not in fields:
        raise DomainError('table_sort_invalid', '不支持此时间字段排序', status_code=422)
    column = fields[filters.time_field]
    expression = column.desc() if filters.time_order == 'desc' else column.asc()
    return (expression.nulls_last(), *fallback)
