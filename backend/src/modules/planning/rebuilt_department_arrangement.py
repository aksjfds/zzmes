from modules.errors import DomainError
from modules.planning.rebuilt_plan_queries import list_rebuilt_operation_tasks


def list_department_arrangement(session, department_code, *, scope, **filters):
    if scope is not None and scope != department_code:
        raise DomainError("department_scope_denied", "只能查看本部门授权工序", status_code=403)
    return list_rebuilt_operation_tasks(session, scope=scope if scope is not None else department_code, **filters)
