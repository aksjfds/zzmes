"""Concrete operation definitions owned by engineering, separate from actual graph nodes."""

from domain.production_operations import QC_NODES
from domain.production_scope import operation_scope, workshop_scope
from sqlalchemy import select

from modules.engineering.persistence_rebuilt import ProductOperationNode
from modules.errors import DomainError
from modules.organization.planning_catalog import WorkshopPlacement
from modules.organization.read_api import workshop_choices


def operation_nodes(session, *, lock=False):
    statement = select(ProductOperationNode).order_by(ProductOperationNode.code)
    if lock:
        statement = statement.with_for_update(read=True)
    return {row.code: {
        "code": row.code, "name": row.name, "department_code": row.department_code,
        "group_code": row.group_code, "workshop_code": row.workshop_code,
    } for row in session.scalars(statement)}


def operation_departments(session):
    return {code: row["department_code"] for code, row in operation_nodes(session).items()}


def planning_nodes(session, *, lock=False):
    return {code: WorkshopPlacement(row["department_code"], row["group_code"], row["workshop_code"])
            for code, row in operation_nodes(session, lock=lock).items()}


def _covers_workshop(node, shop):
    return (
        node["department_code"] == shop["department_code"]
        and (node["workshop_code"] is None or node["workshop_code"] == shop["code"])
        and (node["group_code"] is None or node["group_code"] == shop["group_code"])
    )


def covered_workshop_codes(session, scope, *, operation_node_code=None):
    choices = workshop_choices(session, department_code=scope, codes=workshop_scope(scope), enabled_only=True)
    grants = operation_scope(scope)
    if grants is None and operation_node_code is None:
        return {row["code"] for row in choices}
    nodes = [node for code, node in operation_nodes(session).items()
             if (grants is None or code in grants)
             and (operation_node_code is None or code == operation_node_code)]
    return {shop["code"] for shop in choices if any(_covers_workshop(node, shop) for node in nodes)}


def permitted_nodes(session, scope):
    if scope is None:
        return None
    grants = operation_scope(scope)
    nodes = operation_nodes(session)
    if grants is None:
        return {code for code, node in nodes.items() if node["department_code"] == scope}
    shops = workshop_choices(session, department_code=scope, codes=workshop_scope(scope), enabled_only=True)
    allowed = set()
    for code, node in nodes.items():
        if code not in grants or node["department_code"] != scope:
            continue
        department_wide = node["workshop_code"] is None and node["group_code"] is None
        if department_wide or any(_covers_workshop(node, shop) for shop in shops):
            allowed.add(code)
    return allowed


def require_inspection_worker(session, worker):
    if (not worker["enabled"] or worker["department_code"] != "qc" or worker["pay_type"] != "piece"
            or not any(code in QC_NODES and node["workshop_code"] == worker["workshop_code"]
                       for code, node in operation_nodes(session, lock=True).items())):
        raise DomainError("inspection_worker_invalid", "请选择启用的计件质检工人", path="worker_code")
