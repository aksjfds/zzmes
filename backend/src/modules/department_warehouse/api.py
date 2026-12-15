"""Read the warehouse department's production arrangement."""

from modules.planning.plan_api import list_department_arrangement


def list_arrangement(session, *, scope, **filters):
    return list_department_arrangement(session, "warehouse", scope=scope, **filters)
