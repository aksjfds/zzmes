from modules.engineering.node_api import covered_workshop_codes, operation_nodes, permitted_nodes
from modules.errors import DomainError
from modules.organization import api

from core.database import SessionLocal


def list_process_nodes():
    with SessionLocal() as session:
        return list(operation_nodes(session).values())


def _staff_scope(session, scope, node):
    if scope == "outsource":
        if node not in (None, "OP-OUTSOURCE") or "OP-OUTSOURCE" not in permitted_nodes(session, scope):
            raise DomainError("staff_scope_denied", "无权访问委外档案", status_code=403)
        return {"direct": True, "workshop_codes": ()}
    return {"workshop_codes": covered_workshop_codes(session, scope, operation_node_code=node)}


def list_staff(kind, filters, *, scope):
    with SessionLocal() as session:
        access = _staff_scope(session, scope, filters.operation_node_code)
        return api.list_rebuilt_staff(session, kind, filters, **access)


def save_staff(kind, code, payload, *, create, scope, operation_node_code):
    if scope is None:
        raise DomainError('staff_workshop_denied', '只能由负责部门维护工人或工艺', status_code=403)
    with SessionLocal.begin() as session:
        access = _staff_scope(session, scope, operation_node_code)
        return api.save_rebuilt_staff(session, kind, code, payload, create=create, **access)
