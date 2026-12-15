from collections.abc import Callable
from typing import Annotated

from auth_dependencies import get_current_user, require_csrf
from domain.permissions import require_grant
from domain.production_scope import ProductionScope
from fastapi import Depends

CurrentUser = Annotated[dict, Depends(get_current_user)]
CsrfUser = Annotated[dict, Depends(require_csrf)]


def production_scope(user):
    department = user['department_code']
    if department and user['position'] == 'worker':
        return ProductionScope(department, (), ())
    if department and user['position'] == 'clerk':
        return ProductionScope(department, user['operation_node_codes'], user['workshop_codes'])
    return department


def require_any_permission(*required: str, csrf: bool = False) -> Callable:
    dependency = require_csrf if csrf else get_current_user

    def permission_dependency(user: Annotated[dict, Depends(dependency)]) -> dict:
        require_grant(user['permissions'], *required)
        return user

    return permission_dependency
