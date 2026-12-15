from sqlalchemy import select

from modules.organization.persistence import Workshop


def workshop_choices(session, *, department_code=None, group_code=None, codes=None, enabled_only=False):
    statement = select(Workshop)
    for column, value in ((Workshop.department_code, department_code), (Workshop.group_code, group_code)):
        if value is not None:
            statement = statement.where(column == value)
    if enabled_only:
        statement = statement.where(Workshop.enabled.is_(True))
    if codes is not None:
        statement = statement.where(Workshop.code.in_(codes))
    return [{
        "code": row.code, "name": row.name, "department_code": row.department_code,
        "group_code": row.group_code,
    } for row in session.scalars(statement.order_by(Workshop.code))]
