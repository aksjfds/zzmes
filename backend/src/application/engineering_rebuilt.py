from functools import partial

from modules.engineering import api
from modules.engineering.node_api import (
    covered_workshop_codes,
    operation_departments,
    planning_nodes,
)
from modules.engineering.rebuilt_planning_api import create_processing_route
from modules.errors import DomainError
from modules.organization.planning_catalog import process_locations, require_scope
from modules.planning.rebuilt_version_usage import has_protected_engineering_references
from modules.sales.rebuilt_customer_api import missing_customer_codes

from database import SessionLocal


def list_products(*, search, customer_code, offset, limit, published_only):
    with SessionLocal() as session:
        return api.list_rebuilt_products(
            session, search=search, customer_code=customer_code, offset=offset, limit=limit, published_only=published_only,
        )


def get_product(product_code, version, edition, *, published_only):
    with SessionLocal() as session:
        # The response reads the revision, flat graph and shared BOM in separate queries.
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.get_rebuilt_product(session, product_code, version, edition, published_only=published_only)


def list_editions(product_code, *, published_only):
    with SessionLocal() as session:
        return api.list_rebuilt_editions(session, product_code, published_only=published_only)


def search_customer_codes(*, customer_code, keyword, limit):
    with SessionLocal() as session:
        return api.search_rebuilt_customer_codes(session, customer_code=customer_code, keyword=keyword, limit=limit)


def create_product(payload):
    with SessionLocal.begin() as session:
        return api.create_rebuilt_product(
            session, payload, missing_customer_codes=partial(missing_customer_codes, session),
        )


def update_product(product_code, version, edition, payload):
    with SessionLocal.begin() as session:
        return api.update_rebuilt_product(
            session, product_code, version, edition, payload,
            product_in_use=partial(has_protected_engineering_references, session),
        )


def create_version(product_code, payload):
    with SessionLocal.begin() as session:
        return api.create_rebuilt_version(session, product_code, payload)


def create_edition(product_code, version, payload):
    with SessionLocal.begin() as session:
        return api.create_rebuilt_edition(session, product_code, version, payload)


def replace_customer_codes(product_code, version, edition, payload):
    with SessionLocal.begin() as session:
        return api.replace_rebuilt_customer_codes(
            session, product_code, version, edition, payload,
            missing_customer_codes=partial(missing_customer_codes, session),
        )


def replace_bom(product_code, version, edition, payload):
    with SessionLocal.begin() as session:
        return api.replace_rebuilt_bom(
            session, product_code, version, edition, payload,
            version_in_use=partial(has_protected_engineering_references, session),
        )


def update_assembly_labels(product_code, version, edition, payload):
    with SessionLocal.begin() as session:
        return api.update_rebuilt_assembly_labels(
            session, product_code, version, edition, payload,
            version_in_use=partial(has_protected_engineering_references, session),
        )


def save_route(product_code, version, edition, payload, *, allow_custom_assembly_numbers):
    with SessionLocal.begin() as session:
        references = partial(has_protected_engineering_references, session)
        return api.save_rebuilt_route(
            session, product_code, version, edition, payload, operation_nodes=operation_departments(session),
            version_in_use=references, edition_in_use=references,
            allow_custom_assembly_numbers=allow_custom_assembly_numbers,
        )


def publish_edition(product_code, version, edition, payload):
    with SessionLocal.begin() as session:
        return api.publish_rebuilt_edition(
            session, product_code, version, edition, payload, operation_nodes=operation_departments(session),
        )


def configure_processing_route(product_code, payload, *, scope):
    with SessionLocal.begin() as session:
        if scope is not None and scope != payload.department_code:
            raise DomainError("processing_route_scope_denied", "只能维护本部门内部路线", status_code=403)
        if payload.department_code in {"qc", "warehouse"}:
            raise DomainError("processing_route_scope_invalid", "请选择生产工序所属部门", path="department_code")
        api.lock_rebuilt_product(session, product_code)
        position = require_scope(session, payload.scope_kind, payload.scope_code, payload.department_code)
        locations = process_locations(session, {step.process_code for step in payload.steps})
        inspection_shops = {node.workshop_code for node in planning_nodes(session).values()
                            if node.department_code == "qc"}
        allowed = covered_workshop_codes(session, scope) if scope is not None else None
        _validate_processing_steps(payload, position, locations, inspection_shops, allowed)
        return {"data": create_processing_route(session, product_code, payload)}


def _validate_processing_steps(payload, scope, locations, inspection_shops, allowed):
    previous_inspection = True
    for step in payload.steps:
        position = locations.get(step.process_code)
        if position is None:
            raise DomainError("processing_route_process_missing", "请选择启用的工艺及车间", path="steps")
        if position.department_code == "qc":
            if previous_inspection or position.workshop_code not in inspection_shops or step.unit_price is not None:
                raise DomainError("processing_route_inspection_invalid", "检验步骤须接在加工后，使用QC车间且不设单价", path="steps")
            previous_inspection = True
            continue
        if (position.department_code != scope.department_code
                or (scope.group_code is not None and position.group_code != scope.group_code)
                or (scope.workshop_code is not None and position.workshop_code != scope.workshop_code)
                or (allowed is not None and position.workshop_code not in allowed)):
            raise DomainError("processing_route_process_outside_scope", "加工工艺超出内部路线或账户范围", path="steps")
        if step.unit_price is None:
            raise DomainError("processing_route_price_required", "内部路线加工步骤须填写单价", path="steps")
        previous_inspection = False
