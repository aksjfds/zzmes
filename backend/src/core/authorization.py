from collections.abc import Callable
from typing import Annotated

from core.auth_dependencies import get_current_user, require_csrf
from domain.permissions import require_grant
from domain.production_scope import ProductionScope
from fastapi import Depends

CurrentUser = Annotated[dict, Depends(get_current_user)]
CsrfUser = Annotated[dict, Depends(require_csrf)]


def production_scope(user):
    department = user['department_code']
    if department and (user.get('operation_node_codes') is not None or user.get('workshop_codes') is not None
                       or user.get('warehouse_codes') is not None):
        return ProductionScope(department, user.get('operation_node_codes') or (), user.get('workshop_codes') or (),
                               user.get('warehouse_codes') if department == 'warehouse' else None)
    return department


def require_any_permission(*required: str, csrf: bool = False) -> Callable:
    dependency = require_csrf if csrf else get_current_user

    def permission_dependency(user: Annotated[dict, Depends(dependency)]) -> dict:
        require_grant(user['permissions'], *required)
        return user

    return permission_dependency
