"""Page an already authorized relational query before loading related facts."""

from domain.read_cursor import decode_cursor, encode_cursor
from sqlalchemy import select, tuple_

from modules.errors import DomainError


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
