"""Rebuilt version routes, shared assembly BOM, and their publication."""

from collections.abc import Callable, Mapping
from itertools import count

from domain.version_routes import (
    AssemblyChild,
    assign_assembly_outputs,
    check_route_references,
    validate_version_route,
)
from domain.errors import DomainViolation
from schemas.engineering import (
    PublishVersionPayload,
    RouteGraphPayload,
    RouteNodePayload,
    SaveRoutePayload,
    UpdateAssemblyLabelsPayload,
)
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from modules.engineering.persistence import (
    ProductAssembly,
    ProductAssemblyBom,
    ProductMaterial,
    ProductRoute,
    ProductRouteEdge,
    ProductRouteNode,
)
from modules.engineering.commands import (
    FinishingInUse,
    has_published_version,
    insert_route_graph,
    lock_product,
    require_unlocked_finishing,
    touch_product,
)
from modules.engineering.queries import (
    AssemblyBom,
    VersionKey,
    FinishingKey,
    get_version,
    get_version_route,
    get_rebuilt_product,
    read_assemblies,
    read_assembly_bom,
    read_bom,
    read_route_graph,
    routes_with_drafts,
    finishing_filter,
)
from modules.errors import DomainError

type VersionInUse = Callable[[str, str, str], bool]
type OperationNodes = Mapping[str, str]


def _require_draft(session: Session, key: VersionKey):
    version = get_version(session, key)
    if version.state != "draft":
        raise DomainError("published_version_locked", "已发布版本不能修改路线，请创建新版本", status_code=409)
    return version


def _assembly_numbers(nodes: list[RouteNodePayload]) -> set[str]:
    return {node.assembly_code for node in nodes if node.assembly_code is not None}


def _default_assembly_allocator(
    product_code: str, original: RouteGraphPayload, proposed: SaveRoutePayload, existing: AssemblyBom, part_names: dict[str, str],
):
    old_numbers = {node.code: node.assembly_code for node in original.nodes if node.assembly_code is not None}
    assigned = _assembly_numbers(proposed.nodes)
    occupied = {product_code, *part_names, *existing, *assigned}
    serials = count(81)

    def allocate(node_no: str, children: tuple[AssemblyChild, ...]) -> str:
        old_number = old_numbers.get(node_no)
        if old_number is not None and old_number not in assigned:
            number = old_number
        else:
            matches = [number for number, components in existing.items() if components == children and number not in assigned]
            if len(matches) > 1:
                raise DomainError(
                    "assembly_number_ambiguous", "多个装配体的直接子件一致，请选择此节点的产出装配体",
                    path="nodes", element_id=node_no,
                )
            number = matches[0] if matches else _next_assembly_number(product_code, occupied, serials)
        occupied.add(number)
        assigned.add(number)
        return number

    return allocate


def _next_assembly_number(product_code, occupied, serials):
    for suffix in serials:
        number = f"{product_code}-{suffix}"
        if number not in occupied:
            return number


def _check_assembly_numbers(
    nodes: list[RouteNodePayload], original: RouteGraphPayload, existing: AssemblyBom, reserved: set[str],
    *, allow_custom_assembly_numbers: bool,
) -> None:
    old_numbers = {node.code: node.assembly_code for node in original.nodes}
    for node in nodes:
        number = node.assembly_code
        if number in reserved:
            raise DomainError("assembly_number_conflict", "装配体厂编不能与配件或成品厂编相同",
                              path="nodes", element_id=node.code)
        if number is None or number in existing:
            continue
        if not allow_custom_assembly_numbers:
            raise DomainError("assembly_number_permission_required", "自定义装配体厂编需要装配体 BOM 编辑权限",
                              status_code=403, path="nodes", element_id=node.code)
        if old_numbers.get(node.code) is not None:
            raise DomainError("assembly_number_change_requires_bom", "已有装配体的厂编请在装配体 BOM 中编辑",
                              path="nodes", element_id=node.code)


def _assembly_labels(payload: SaveRoutePayload, outputs: set[str]):
    labels = {item.assembly_code: item.assembly_name for item in payload.assembly_labels}
    if len(labels) != len(payload.assembly_labels):
        raise DomainError("duplicate_assembly_label", "同一装配体只能填写一份名称", path="assembly_labels")
    if unknown := labels.keys() - outputs:
        raise DomainError("assembly_not_in_route", "名称必须对应本流程的产出装配体", path="assembly_labels", element_id=min(unknown))
    return labels


def _other_assembly_references(session: Session, route: ProductRoute):
    return set(session.scalars(
        select(ProductRouteNode.assembly_id)
        .join(ProductRoute, ProductRoute.id == ProductRouteNode.route_id)
        .where(
            *finishing_filter(ProductRoute, (route.product_code, route.finishing_code)),
            ProductRoute.id != route.id, ProductRouteNode.assembly_id.is_not(None),
        ).distinct()
    ))


def _assembly_plan(
    session: Session, route: ProductRoute, output_numbers: set[str], derived: AssemblyBom, old_outputs: set[str],
    assemblies: dict[str, ProductAssembly], old_bom: AssemblyBom, labels: dict[str, str],
    finishing_in_use: FinishingInUse,
):
    if not output_numbers and not old_outputs:
        return {}, set(), set()
    key = route.product_code, route.finishing_code
    other_ids = _other_assembly_references(session, route)
    shared = {number for number, row in assemblies.items() if row.id in other_ids}
    obsolete = old_outputs - output_numbers - shared
    requested = {
        number: derived.get(number, old_bom[number] if number in shared else ()) for number in output_numbers
    }
    changed = {number for number, children in requested.items() if old_bom.get(number) != children}
    conflict = next((number for number in sorted(shared & changed) if old_bom[number]), None)
    if conflict is not None:
        raise DomainError(
            "shared_assembly_bom_conflict", "同一表面效果编号下的其他版本正在使用此装配体的组成，请保持 BOM 一致或创建新表面效果",
            status_code=409, path="nodes", element_id=conflict,
        )
    cosmetic_changes = any(number in assemblies and assemblies[number].assembly_name != name for number, name in labels.items())
    if changed or obsolete or cosmetic_changes:
        require_unlocked_finishing(key, finishing_in_use)
        if (changed or obsolete) and has_published_version(session, key):
            raise DomainError("published_finishing_bom", "该表面效果编号下已有版本发布，请创建新表面效果以调整装配体组成",
                              status_code=409, path="nodes")
    return requested, changed, obsolete


def _install_assemblies(
    session: Session, key: FinishingKey, assemblies: dict[str, ProductAssembly], requested: AssemblyBom,
    changed: set[str], labels: dict[str, str], part_names: dict[str, str],
) -> None:
    new_numbers = sorted(requested.keys() - assemblies.keys())
    for number in new_numbers:
        children = requested[number]
        names = [
            part_names[child.item_code] if child.kind == "part" else child.item_code
            for child in children
        ]
        default_name = "（" + "+".join(names)[:493] + "）装配体" if names else "装配体"
        row = ProductAssembly(
            product_code=key[0], finishing_code=key[1], code=number, assembly_name=labels.get(number, default_name),
        )
        session.add(row)
        assemblies[number] = row
    for number, name in labels.items():
        assemblies[number].assembly_name = name
    session.flush()
    session.add_all(ProductMaterial(product_code=key[0], finishing_code=key[1], item_code=number, item_kind="assembly") for number in new_numbers)
    if changed:
        session.execute(delete(ProductAssemblyBom).where(ProductAssemblyBom.assembly_id.in_(sorted(assemblies[n].id for n in changed))))
    session.add_all(
        ProductAssemblyBom(
            product_code=key[0], finishing_code=key[1], assembly_id=assemblies[number].id,
            child_kind=child.kind, part_code=child.item_code if child.kind == "part" else None,
            child_assembly_id=assemblies[child.item_code].id if child.kind == "assembly" else None,
            usage_quantity=child.usage_quantity,
        )
        for number in sorted(changed) for child in requested[number]
    )


def _delete_unused_assemblies(
    session: Session, key: FinishingKey, assemblies: dict[str, ProductAssembly], obsolete: set[str],
) -> None:
    if not obsolete:
        return
    ids = sorted(assemblies[number].id for number in obsolete)
    session.execute(delete(ProductAssemblyBom).where(ProductAssemblyBom.assembly_id.in_(ids)))
    if session.scalar(select(ProductAssemblyBom.id).where(ProductAssemblyBom.child_assembly_id.in_(ids)).limit(1)) is not None:
        raise DomainError("assembly_used_in_bom", "装配体仍是另一装配体的直接子件", status_code=409, path="nodes")
    session.execute(delete(ProductMaterial).where(
        *finishing_filter(ProductMaterial, key), ProductMaterial.item_code.in_(sorted(obsolete)),
    ))
    session.execute(delete(ProductAssembly).where(ProductAssembly.id.in_(ids)))


def save_rebuilt_route(
    session: Session, product_code: str, finishing_code: str, version: str, payload: SaveRoutePayload,
    *, operation_nodes: OperationNodes, finishing_in_use: FinishingInUse, version_in_use: VersionInUse,
    allow_custom_assembly_numbers: bool = False,
):
    product = lock_product(session, product_code, expected_revision=payload.expected_revision)
    key = product_code, finishing_code, version
    _require_draft(session, key)
    if version_in_use(*key):
        raise DomainError("version_route_in_use", "该版本路线已被计划、库存或交接引用", status_code=409)
    route = get_version_route(session, key)
    original = read_route_graph(session, route)
    parts = read_bom(session, key[:2])
    part_names = {row["part_code"]: row["part_name"] for row in parts}
    quantities = {row["part_code"]: row["usage_quantity"] for row in parts}
    assemblies, old_bom = read_assembly_bom(session, key[:2])
    _check_assembly_numbers(
        payload.nodes, original, old_bom, {product_code, *part_names},
        allow_custom_assembly_numbers=allow_custom_assembly_numbers,
    )
    allocate = _default_assembly_allocator(product_code, original, payload, old_bom, part_names)
    try:
        nodes = assign_assembly_outputs(
            payload.nodes, payload.edges, part_quantities=quantities, operation_nodes=operation_nodes, allocate=allocate,
        )
        derived = validate_version_route(nodes, payload.edges, part_quantities=quantities, operation_nodes=operation_nodes)
        numbers = _assembly_numbers(nodes)
        labels = _assembly_labels(payload, numbers)
        requested, changed, obsolete = _assembly_plan(
            session, route, numbers, derived, _assembly_numbers(original.nodes), assemblies, old_bom, labels, finishing_in_use,
        )
    except (DomainViolation, DomainError) as error:
        if payload.assembly_labels or isinstance(error, DomainError) and error.code not in {
            "assembly_number_ambiguous", "shared_assembly_bom_conflict", "published_finishing_bom", "finishing_bom_locked",
        }:
            raise
        check_route_references(payload.nodes, payload.edges, quantities, operation_nodes, draft=True)
        # No shared BOM or normalized node has been written at this point.
        route.draft_graph = {
            "graph": payload.model_dump(mode="json", include={"nodes", "edges"}, exclude_none=True),
            "message": error.message, "element_id": error.element_id, "path": error.path, "code": error.code,
        }
        touch_product(session, product)
        return get_rebuilt_product(session, *key)
    route.draft_graph = None
    _install_assemblies(session, key[:2], assemblies, requested, changed, labels, part_names)
    session.execute(delete(ProductRouteEdge).where(ProductRouteEdge.route_id == route.id))
    session.execute(delete(ProductRouteNode).where(ProductRouteNode.route_id == route.id))
    insert_route_graph(session, route, RouteGraphPayload(nodes=nodes, edges=payload.edges), assemblies)
    _delete_unused_assemblies(session, key[:2], assemblies, obsolete)
    touch_product(session, product)
    return get_rebuilt_product(session, *key)


def publish_rebuilt_version(
    session: Session, product_code: str, finishing_code: str, version: str, payload: PublishVersionPayload,
    *, operation_nodes: OperationNodes,
):
    product = lock_product(session, product_code, expected_revision=payload.expected_revision)
    key = product_code, finishing_code, version
    record = _require_draft(session, key)
    route = get_version_route(session, key)
    if route.draft_graph is not None:
        draft = route.draft_graph
        raise DomainError(draft["code"], draft["message"], path=draft["path"], element_id=draft["element_id"])
    graph = read_route_graph(session, route)
    quantities = {row["part_code"]: row["usage_quantity"] for row in read_bom(session, key[:2])}
    derived = validate_version_route(
        graph.nodes, graph.edges, part_quantities=quantities, operation_nodes=operation_nodes, complete=True,
    )
    _, saved = read_assembly_bom(session, key[:2])
    if derived != saved:
        raise DomainError("version_bom_mismatch", "该版本路线的装配体与该表面效果编号的共享 BOM 不一致", status_code=409, path="nodes")
    record.state = "published"
    touch_product(session, product)
    return get_rebuilt_product(session, *key)


def update_rebuilt_assembly_labels(
    session: Session, product_code: str, finishing_code: str, version: str, payload: UpdateAssemblyLabelsPayload,
    *, finishing_in_use: FinishingInUse,
):
    product = lock_product(session, product_code, expected_revision=payload.expected_revision)
    key = product_code, finishing_code, version
    _require_draft(session, key)
    route = get_version_route(session, key)
    outputs = _assembly_numbers(read_route_graph(session, route).nodes)
    assemblies = {row.code: row for row in read_assemblies(session, key[:2])}
    items = {item.assembly_code: item for item in payload.items}
    if len(items) != len(payload.items):
        raise DomainError("duplicate_assembly_label", "同一装配体只能修改一次", path="items")
    if missing := items.keys() - outputs:
        raise DomainError("assembly_not_in_route", "只能修改此版本的产出装配体", path="items", element_id=min(missing))
    renamed = {
        current: item.new_assembly_code for current, item in items.items()
        if item.new_assembly_code is not None and item.new_assembly_code != current
    }
    changed_names = {
        current: item.assembly_name for current, item in items.items()
        if item.assembly_name is not None and item.assembly_name != assemblies[current].assembly_name
    }
    changed_remarks = {
        current: item.remark or None for current, item in items.items()
        if "remark" in item.model_fields_set and (item.remark or None) != assemblies[current].remark
    }
    if changed_names or changed_remarks or renamed:
        require_unlocked_finishing(key[:2], finishing_in_use)
        if renamed:
            _rename_assemblies(session, key[:2], assemblies, renamed)
        for number, name in changed_names.items():
            assemblies[number].assembly_name = name
        for number, remark in changed_remarks.items():
            assemblies[number].remark = remark
        touch_product(session, product)
    return get_rebuilt_product(session, *key)


def _rename_assemblies(
    session: Session, key: FinishingKey, assemblies: dict[str, ProductAssembly], renamed: dict[str, str],
) -> None:
    if has_published_version(session, key):
        raise DomainError("published_finishing_bom", "该表面效果编号下已有版本发布，请创建新表面效果以调整装配体厂编", status_code=409)
    new_numbers = set(renamed.values())
    occupied = set(session.scalars(select(ProductMaterial.item_code).where(
        *finishing_filter(ProductMaterial, key), ProductMaterial.item_code.in_(sorted(new_numbers)),
    )))
    if len(new_numbers) != len(renamed) or occupied:
        raise DomainError("assembly_number_conflict", "新装配体厂编重复或已被占用", path="items")
    session.execute(delete(ProductMaterial).where(
        *finishing_filter(ProductMaterial, key), ProductMaterial.item_code.in_(sorted(renamed)),
    ))
    for old_number, new_number in renamed.items():
        assemblies[old_number].code = new_number
    for route in routes_with_drafts(session, key):
        graph = RouteGraphPayload.model_validate(route.draft_graph["graph"])
        for node in graph.nodes:
            if node.assembly_code in renamed:
                node.assembly_code = renamed[node.assembly_code]
        route.draft_graph = {**route.draft_graph, "graph": graph.model_dump(mode="json", exclude_none=True)}
    session.flush()
    session.add_all(
        ProductMaterial(product_code=key[0], finishing_code=key[1], item_code=number, item_kind="assembly")
        for number in sorted(new_numbers)
    )
