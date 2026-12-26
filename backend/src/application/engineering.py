from functools import partial

from modules.engineering import api
from modules.engineering.node_api import (
    operation_departments,
    processing_node_scopes,
)
from modules.engineering.planning_api import (
    create_process_set, list_process_sets, lock_process_set_for_edit, published_next_operations, update_process_set,
)
from modules.errors import DomainError
from modules.organization.planning_catalog import (
    add_process_names, process_locations, route_processes, route_scope_labels, staff_labels_projection,
)
from modules.planning.version_usage import has_protected_engineering_references, process_set_in_use, task_process_sets
from modules.sales.customer_api import matching_customer_codes_query, missing_customer_codes

from core.database import SessionLocal


def list_products(*, search, customer_code, offset, limit, published_only, product_code=None, ascending=False):
    with SessionLocal() as session:
        return api.list_rebuilt_products(
            session, search=search, customer_code=customer_code, offset=offset, limit=limit, published_only=published_only,
            product_code=product_code, ascending=ascending,
            matching_customers=matching_customer_codes_query(search) if search else None,
        )


def get_product(product_code, finishing_code, version, *, published_only):
    with SessionLocal() as session:
        # The response reads the revision, flat graph and shared BOM in separate queries.
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.get_rebuilt_product(session, product_code, finishing_code, version, published_only=published_only)


def list_versions(product_code, *, published_only):
    with SessionLocal() as session:
        return api.list_rebuilt_versions(session, product_code, published_only=published_only)


def search_customer_codes(*, customer_code, keyword, limit):
    with SessionLocal() as session:
        return api.search_rebuilt_customer_codes(session, customer_code=customer_code, keyword=keyword, limit=limit)


def create_product(payload):
    with SessionLocal.begin() as session:
        return api.create_rebuilt_product(
            session, payload, missing_customer_codes=partial(missing_customer_codes, session),
        )


def update_product(product_code, finishing_code, version, payload):
    with SessionLocal.begin() as session:
        return api.update_rebuilt_product(
            session, product_code, finishing_code, version, payload,
            product_in_use=partial(has_protected_engineering_references, session),
        )


def create_finishing(product_code, payload):
    with SessionLocal.begin() as session:
        return api.create_rebuilt_finishing(session, product_code, payload)


def create_version(product_code, finishing_code, payload):
    with SessionLocal.begin() as session:
        return api.create_rebuilt_version(session, product_code, finishing_code, payload)


def replace_customer_codes(product_code, finishing_code, version, payload):
    with SessionLocal.begin() as session:
        return api.replace_rebuilt_customer_codes(
            session, product_code, finishing_code, version, payload,
            missing_customer_codes=partial(missing_customer_codes, session),
        )


def replace_bom(product_code, finishing_code, version, payload):
    with SessionLocal.begin() as session:
        return api.replace_rebuilt_bom(
            session, product_code, finishing_code, version, payload,
            finishing_in_use=partial(has_protected_engineering_references, session),
        )


def update_assembly_labels(product_code, finishing_code, version, payload):
    with SessionLocal.begin() as session:
        return api.update_rebuilt_assembly_labels(
            session, product_code, finishing_code, version, payload,
            finishing_in_use=partial(has_protected_engineering_references, session),
        )


def save_route(product_code, finishing_code, version, payload, *, allow_custom_assembly_numbers):
    with SessionLocal.begin() as session:
        references = partial(has_protected_engineering_references, session)
        return api.save_rebuilt_route(
            session, product_code, finishing_code, version, payload, operation_nodes=operation_departments(session),
            finishing_in_use=references, version_in_use=references,
            allow_custom_assembly_numbers=allow_custom_assembly_numbers,
        )


def publish_version(product_code, finishing_code, version, payload):
    with SessionLocal.begin() as session:
        return api.publish_rebuilt_version(
            session, product_code, finishing_code, version, payload, operation_nodes=operation_departments(session),
        )


def process_set_catalog(scope, *, keyword, before_id):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        scopes = dict(processing_node_scopes(session, scope).values())
        result = list_process_sets(
            session, scope, scopes, staff_labels_projection("processes"),
            task_sets=task_process_sets(), keyword=keyword, before_id=before_id, limit=20,
        )
        add_process_names(session, result["data"])
        return result


def process_set_scopes(scope):
    with SessionLocal() as session:
        scopes = {key for key, _ in processing_node_scopes(session, scope).values()}
        return [{"kind": kind, "code": code, "label": label}
                for kind, code, label in route_scope_labels(session, scope)
                if (kind, code) in scopes]


def _scope_shops(session, scope, department, kind, code, *, lock=False):
    nodes = processing_node_scopes(session, scope, department=department, lock=lock)
    shops = dict(nodes.values()).get((kind, code))
    if not shops:
        raise DomainError("process_set_scope_invalid", "请选择有直属加工工序的授权部门或车间组", path="scope_code")
    return shops


def process_set_next_operations(scope, product_code, kind, code):
    with SessionLocal() as session:
        nodes = processing_node_scopes(session, scope)
        operations = [op for op, (key, _) in nodes.items() if key == (kind, code)]
        if not operations:
            raise DomainError("process_set_scope_invalid", "请选择授权范围内的工序", path="scope_code")
        return published_next_operations(session, product_code, operations)


def process_set_processes(scope, *, scope_kind, scope_code, **filters):
    with SessionLocal() as session:
        shops = _scope_shops(session, scope, scope, scope_kind, scope_code)
        return route_processes(session, shops, **filters)


def configure_process_set(product_code, payload, *, scope, set_id=None):
    with SessionLocal.begin() as session:
        if scope is not None and scope != payload.department_code:
            raise DomainError("process_set_scope_denied", "只能维护本部门工艺路线", status_code=403)
        if payload.department_code in {"qc", "warehouse"}:
            raise DomainError("process_set_scope_invalid", "请选择生产工序所属部门", path="department_code")
        api.lock_rebuilt_product(session, product_code)
        allowed = _scope_shops(session, scope, payload.department_code, payload.scope_kind, payload.scope_code, lock=True)
        codes = {member.process_code for member in payload.members}
        if len(codes) != len(payload.members):
            raise DomainError("process_set_duplicate", "路线内工艺不能重复", path="members")
        locations = process_locations(session, codes)
        if locations.keys() != codes or any(
            place.department_code != payload.department_code or (
                place.workshop_code not in allowed and not (
                    place.workshop_code is None and payload.scope_kind == "group" and place.group_code == payload.scope_code == "G-ASSEMBLY"
                )
            )
            for place in locations.values()
        ):
            raise DomainError("process_set_invalid", "请选择适用范围内启用的加工工艺", path="members")
        if set_id is None:
            data = create_process_set(session, product_code, payload)
        else:
            route = lock_process_set_for_edit(session, product_code, set_id, payload)
            if process_set_in_use(session, set_id):
                raise DomainError("process_set_in_use", "路线已被任务引用，请刷新后另存新版本", status_code=409)
            data = update_process_set(session, route, payload)
        add_process_names(session, [data])
        return {"data": data}
