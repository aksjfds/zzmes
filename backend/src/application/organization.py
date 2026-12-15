from modules.engineering.node_api import covered_workshop_codes, operation_nodes
from modules.errors import DomainError
from modules.organization import api

from database import SessionLocal


def list_process_nodes():
    with SessionLocal() as session:
        return list(operation_nodes(session).values())


def list_staff(kind, filters, *, scope):
    with SessionLocal() as session:
        codes = covered_workshop_codes(session, scope, operation_node_code=filters.operation_node_code)
        return api.list_rebuilt_staff(session, kind, filters, workshop_codes=codes)


def save_staff(kind, code, payload, *, create, scope, operation_node_code):
    if scope is None:
        raise DomainError('staff_workshop_denied', '只能由负责部门维护工人或工艺', status_code=403)
    with SessionLocal.begin() as session:
        codes = covered_workshop_codes(session, scope, operation_node_code=operation_node_code)
        return api.save_rebuilt_staff(session, kind, code, payload, create=create, workshop_codes=codes)
