from sqlalchemy import select

from modules.organization.persistence import Workshop


def workshop_choices(session, *, department_code=None, group_code=None, codes=None, enabled_only=False):
    cache = session.info.get("read_catalog")
    codes = None if codes is None else tuple(sorted(set(codes)))
    key = ("workshops", department_code, group_code, codes, enabled_only)
    if cache is not None and key in cache:
        return [row.copy() for row in cache[key]]
    statement = select(Workshop)
    for column, value in ((Workshop.department_code, department_code), (Workshop.group_code, group_code)):
        if value is not None:
            statement = statement.where(column == value)
    if enabled_only:
        statement = statement.where(Workshop.enabled.is_(True))
    if codes is not None:
        statement = statement.where(Workshop.code.in_(codes))
    rows = [{
        "code": row.code, "name": row.name, "department_code": row.department_code,
        "group_code": row.group_code,
    } for row in session.scalars(statement.order_by(Workshop.code))]
    if cache is not None:
        cache[key] = [row.copy() for row in rows]
    return rows
