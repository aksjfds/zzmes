"""Page an already authorized relational query before loading related facts."""

from domain.read_cursor import decode_cursor, encode_cursor
from sqlalchemy import func, select, tuple_

from modules.errors import DomainError


def numbered_query(session, query, keys, page_number, limit, *, descending=True, has_cursor=False):
    """Count authorized rows only on request. For a jump, seek from the preceding page's last key."""
    if page_number is None:
        return query, None
    base = query.order_by(None)
    total = session.scalar(select(func.count()).select_from(base.subquery()))
    if page_number == 1 or has_cursor:
        return query, total
    position = (page_number - 1) * limit
    if position >= total:
        return query.where(False), total
    order = [key.desc() if descending else key.asc() for key in keys]
    labels = [f"page_key_{index}" for index in range(len(keys))]
    ranked = base.add_columns(
        *(key.label(label) for key, label in zip(keys, labels, strict=True)),
        func.row_number().over(order_by=order).label("page_position"),
    ).subquery()
    boundary = session.execute(
        select(*(ranked.c[label] for label in labels)).where(ranked.c.page_position == position),
    ).one_or_none()
    if boundary is None:
        return query.where(False), total
    values = tuple(boundary)
    condition = tuple_(*keys) < values if descending else tuple_(*keys) > values
    return query.where(condition), total


def read_list_page(session, query, keys, *, page_number, cursor, limit, descending=False):
    if page_number is None:
        rows, following = read_page(session, query, keys, cursor=cursor, limit=limit, descending=descending)
        return rows, following, None
    facts = query.order_by(None).subquery()
    if page_number == 1 and cursor is None:
        statement = select(facts, func.count().over().label("_page_total"))
        rows, following = read_page(session, statement, keys, limit=limit, descending=descending)
        total = 0
        for row in rows:
            total = row.pop("_page_total")
        return rows, following, total
    statement, total = numbered_query(
        session, select(facts), [facts.c[key] for key in keys], page_number, limit,
        descending=descending, has_cursor=cursor is not None,
    )
    rows, following = read_page(session, statement, keys, cursor=cursor, limit=limit, descending=descending)
    return rows, following, total


def read_page(session, query, keys, *, cursor=None, limit=50, descending=False):
    if type(limit) is not int or not 1 <= limit <= 500:
        raise DomainError("read_limit_invalid", "读取条数须在1至500之间", status_code=422)
    facts = query.order_by(None).subquery()
    columns = [facts.c[key] for key in keys]
    statement = select(facts)
    if cursor is not None:
        values = decode_cursor(cursor, len(keys))
        if any(type(value) is not column.type.python_type for column, value in zip(columns, values, strict=True)):
            raise DomainError("read_cursor_invalid", "分页游标类型无效，请从首页重新读取", status_code=422)
        statement = statement.where(tuple_(*columns) < values if descending else tuple_(*columns) > values)
    statement = statement.order_by(*(column.desc() if descending else column.asc() for column in columns))
    rows = [dict(row) for row in session.execute(statement.limit(limit + 1)).mappings()]
    page = rows[:limit]
    following = encode_cursor([page[-1][key] for key in keys]) if len(rows) > limit else None
    return page, following
