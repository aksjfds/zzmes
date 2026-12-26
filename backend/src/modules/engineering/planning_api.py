"""Published graph, material and immutable process-set references."""

from collections import defaultdict

from domain.version_routes import AssemblyChild
from domain.material_routes import MaterialEntry
from domain.plan_routes import RouteDesign
from domain.production_operations import ENTRY_NODES, QC_NODES
from schemas.engineering import RouteGraphPayload
from sqlalchemy import and_, delete, func, literal, or_, select, tuple_, union_all
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import aliased

from modules.engineering.persistence import (
    ProcessSet,
    ProcessSetMember,
    Product,
    ProductAssembly,
    ProductAssemblyBom,
    ProductVersion,
    ProductFinishing,
    ProductMapping,
    ProductMaterial,
    ProductOperationNode,
    ProductPart,
    ProductPartBom,
    ProductRoute,
    ProductRouteEdge,
    ProductRouteNode,
)
from modules.engineering.queries import (
    finishing_join,
    get_version_route,
    read_route_graph,
)
from modules.errors import DomainError


def outsource_process_for_node(route_id, node_code):
    node = ProductRouteNode
    return select(node.outsource_process).where(
        node.route_id == route_id, node.code == node_code, node.operation_node_code == "OP-OUTSOURCE",
    ).scalar_subquery()


def product_names_by_codes(session, codes: set[str]) -> dict[str, str]:
    if not codes:
        return {}
    return dict(session.execute(select(Product.code, Product.product_name).where(Product.code.in_(codes))).all())


def part_names_by_codes(session, keys: set[tuple[str, str]]) -> dict[tuple[str, str], str]:
    if not keys:
        return {}
    part = ProductPart
    query = select(part.product_code, part.code, part.part_name).where(tuple_(part.product_code, part.code).in_(keys))
    return {(product, code): name for product, code, name in session.execute(query)}


def material_labels_projection(*, include_finishing_name=False):
    material = ProductMaterial
    query = select(
        material.product_code, material.finishing_code, material.item_code, material.item_kind,
        Product.product_name,
        func.coalesce(ProductPart.part_name, ProductAssembly.assembly_name, Product.product_name).label("item_name"),
    ).select_from(material).join(Product, Product.code == material.product_code).outerjoin(ProductPart, and_(
        ProductPart.product_code == material.product_code, ProductPart.code == material.part_code,
    )).outerjoin(ProductAssembly, and_(
        ProductAssembly.product_code == material.product_code, ProductAssembly.finishing_code == material.finishing_code,
        ProductAssembly.code == material.assembly_code,
    ))
    if include_finishing_name:
        query = query.add_columns(ProductFinishing.finishing_name).join(ProductFinishing, finishing_join(material))
    return query.subquery()


def machining_operation_names(session, keys):
    """Resolve recorded route nodes only, excluding inspection and stock entries."""
    if not keys:
        return {}
    node, operation = ProductRouteNode, ProductOperationNode
    query = select(node.route_id, node.code, operation.name).join_from(
        node, operation, operation.code == node.operation_node_code,
    ).where(tuple_(node.route_id, node.code).in_(keys),
            operation.code.not_in(ENTRY_NODES | QC_NODES | {"OP-BUY"}))
    return {(route, code): name for route, code, name in session.execute(query)}


def assembly_nodes_projection():
    return select(
        ProductRouteNode.route_id, ProductRouteNode.code, ProductAssembly.code.label("target"),
    ).join_from(ProductRouteNode, ProductAssembly, ProductAssembly.id == ProductRouteNode.assembly_id).subquery()


def assembly_components(session, keys):
    """Direct children of the requested assembly finishings, including nested assemblies."""
    bom, parent = ProductAssemblyBom, ProductAssembly
    child = ProductAssembly.__table__.alias("child")
    labels = material_labels_projection()
    code = func.coalesce(bom.part_code, child.c.code)
    query = select(
        parent.product_code, parent.finishing_code, parent.code, code, labels.c.item_name, bom.usage_quantity,
    ).select_from(parent).join(bom, bom.assembly_id == parent.id).outerjoin(
        child, child.c.id == bom.child_assembly_id,
    ).join(labels, and_(
        labels.c.product_code == parent.product_code, labels.c.finishing_code == parent.finishing_code, labels.c.item_code == code,
    )).where(tuple_(parent.product_code, parent.finishing_code, parent.code).in_(keys)).order_by(code)
    result = defaultdict(list)
    for product, finishing_code, target, item, name, usage in session.execute(query):
        result[product, finishing_code, target].append((item, name, usage))
    return result


def part_first_operations():
    edge, origin = ProductRouteEdge, ProductRouteNode
    return select(edge.route_id, edge.target_node_code, origin.part_code).join_from(
        edge, origin, and_(origin.route_id == edge.route_id, origin.code == edge.source_node_code),
    ).where(origin.part_code.is_not(None)).subquery()


def published_next_operations(session, product_code, operations):
    route, version, edge = ProductRoute, ProductVersion, ProductRouteEdge
    node, target = ProductRouteNode, aliased(ProductRouteNode)
    query = select(target.operation_node_code).select_from(route).join(version, and_(
        version.product_code == route.product_code, version.finishing_code == route.finishing_code, version.version == route.version,
    )).join(node, node.route_id == route.id).join(edge, and_(
        edge.route_id == route.id, edge.source_node_code == node.code,
    )).join(target, and_(
        target.route_id == route.id, target.code == edge.target_node_code,
    )).where(
        route.product_code == product_code, version.state == "published",
        node.operation_node_code.in_(operations), target.operation_node_code.is_not(None),
    ).distinct().order_by(target.operation_node_code)
    return list(session.scalars(query))


def operation_neighbors(session, keys):
    """Only the immediate operation on each side of the requested route nodes."""
    if not keys:
        return {}
    edge, node = ProductRouteEdge, ProductRouteNode
    neighbors = defaultdict(lambda: (set(), set()))
    branches = []
    for direction, (origin, other) in enumerate((
        (edge.target_node_code, edge.source_node_code), (edge.source_node_code, edge.target_node_code),
    )):
        query = select(literal(direction), edge.route_id, origin, node.operation_node_code).join_from(
            edge, node, and_(node.route_id == edge.route_id, node.code == other),
        ).where(tuple_(edge.route_id, origin).in_(sorted(keys)), node.operation_node_code.is_not(None))
        branches.append(query)
    for direction, route, code, operation in session.execute(union_all(*branches)):
        neighbors[route, code][direction].add(operation)
    return neighbors


def route_edge_references():
    return select(ProductRouteEdge.route_id, ProductRouteEdge.source_node_code, ProductRouteEdge.target_node_code).subquery()


def customer_product_mappings(session, customer_code, codes):
    return {row.customer_product_code: (row.product_code, row.finishing_code)
            for row in session.scalars(select(ProductMapping).where(
                ProductMapping.customer_code == customer_code, ProductMapping.customer_product_code.in_(set(codes)),
            ))}


def search_published_versions(session, keyword, limit):
    version = ProductVersion
    query = select(
        version.product_code, version.finishing_code, version.version, Product.product_name,
        ProductFinishing.finishing_name,
    ).join_from(version, Product, Product.code == version.product_code).join(
        ProductFinishing, finishing_join(version),
    ).where(version.state == "published")
    if term := keyword.strip():
        factory = version.product_code + "-" + version.finishing_code + version.version
        query = query.where(or_(factory.icontains(term, autoescape=True), Product.product_name.icontains(term, autoescape=True),
                               ProductFinishing.finishing_name.icontains(term, autoescape=True)))
    query = query.order_by(version.product_code, version.finishing_code.desc(), version.version.desc()).limit(limit)
    return [dict(row) for row in session.execute(query).mappings()]


def published_versions(product_code, finishing_code):
    return select(ProductVersion.version).where(
        ProductVersion.product_code == product_code, ProductVersion.finishing_code == finishing_code,
        ProductVersion.state == "published",
    )


def read_published_designs(session, keys):
    keys = set(keys)
    if not keys:
        return {}
    headers = list(session.execute(select(ProductVersion, ProductRoute).outerjoin(ProductRoute, and_(
        ProductRoute.product_code == ProductVersion.product_code, ProductRoute.finishing_code == ProductVersion.finishing_code,
        ProductRoute.version == ProductVersion.version,
    )).where(tuple_(ProductVersion.product_code, ProductVersion.finishing_code, ProductVersion.version).in_(sorted(keys)))))
    if {(row.product_code, row.finishing_code, row.version) for row, _ in headers} != keys:
        raise DomainError("version_not_found", "工程版本不存在", status_code=404)
    if any(row.state != "published" for row, _ in headers):
        raise DomainError("plan_version_not_published", "请选择已发布的工程版本", status_code=409, path="version")
    if any(route is None for _, route in headers):
        raise DomainError("version_route_missing", "该版本缺少工艺路线", status_code=409)
    route_ids = {route.id for _, route in headers}
    finishings = sorted({key[:2] for key in keys})
    assemblies = list(session.scalars(select(ProductAssembly).where(
        tuple_(ProductAssembly.product_code, ProductAssembly.finishing_code).in_(finishings),
    )))
    assembly_codes = {row.id: row.code for row in assemblies}
    boms = {(row.product_code, row.finishing_code): {} for row in assemblies}
    for row in assemblies:
        boms[row.product_code, row.finishing_code][row.code] = []
    for row in session.scalars(select(ProductAssemblyBom).where(
        tuple_(ProductAssemblyBom.product_code, ProductAssemblyBom.finishing_code).in_(finishings),
    )):
        code = row.part_code if row.child_kind == "part" else assembly_codes[row.child_assembly_id]
        boms[row.product_code, row.finishing_code][assembly_codes[row.assembly_id]].append(
            AssemblyChild(row.child_kind, code, row.usage_quantity))
    parts, materials, nodes, edges = defaultdict(dict), defaultdict(dict), defaultdict(list), defaultdict(list)
    for row in session.scalars(select(ProductPartBom).where(
        tuple_(ProductPartBom.product_code, ProductPartBom.finishing_code).in_(finishings),
    )):
        parts[row.product_code, row.finishing_code][row.part_code] = row.usage_quantity
    for row in session.scalars(select(ProductMaterial).where(
        tuple_(ProductMaterial.product_code, ProductMaterial.finishing_code).in_(finishings),
    )):
        materials[row.product_code, row.finishing_code][row.item_code] = row.item_kind
    for row in session.scalars(select(ProductRouteNode).where(ProductRouteNode.route_id.in_(route_ids)).order_by(ProductRouteNode.code)):
        nodes[row.route_id].append({
            **{field: getattr(row, field) for field in ("code", "node_kind", "part_code", "operation_node_code", "outsource_process", "x", "y", "display")},
            "assembly_code": assembly_codes[row.assembly_id] if row.assembly_id is not None else None,
        })
    for row in session.scalars(select(ProductRouteEdge).where(ProductRouteEdge.route_id.in_(route_ids)).order_by(ProductRouteEdge.code)):
        edges[row.route_id].append({field: getattr(row, field) for field in ("code", "source_node_code", "target_node_code", "display")})
    result = {}
    for version, route in headers:
        key = version.product_code, version.finishing_code, version.version
        graph = RouteGraphPayload.model_validate({"nodes": nodes[route.id], "edges": edges[route.id]})
        result[key] = RouteDesign(
            route_id=route.id, nodes=tuple(graph.nodes), edges=tuple(graph.edges),
            part_quantities=parts[key[:2]], assemblies={code: tuple(sorted(children, key=lambda child: (child.kind, child.item_code)))
                                                      for code, children in boms.get(key[:2], {}).items()},
            entry_points={node.code: node.operation_node_code for node in graph.nodes if node.operation_node_code in ENTRY_NODES | {"OP-BUY"}},
            material_kinds=materials[key[:2]],
        )
    return result


def read_published_design(session, key):
    return read_published_designs(session, {key})[key]


def process_price_projection():
    return select(ProcessSetMember.process_set_id, ProcessSetMember.process_code, ProcessSetMember.unit_price).subquery()


def process_set_members_projection():
    return select(ProcessSetMember.process_set_id, ProcessSetMember.process_code, ProcessSetMember.step_no,
                  ProcessSetMember.inspection_after).subquery()


def process_set_summary_projection():
    return select(ProcessSet.id, ProcessSet.set_version, ProcessSetMember.process_code, ProcessSetMember.step_no,
                  ProcessSetMember.inspection_after).join(
        ProcessSetMember, ProcessSetMember.process_set_id == ProcessSet.id,
    ).subquery()


def process_sets(session, product_code, department_code, *, scope_key=None, lock=False):
    statement = select(ProcessSet).where(
        ProcessSet.product_code == product_code, ProcessSet.department_code == department_code,
    ).order_by(ProcessSet.id)
    if scope_key is not None:
        kind, code = scope_key
        statement = statement.where(ProcessSet.scope_kind == kind, ProcessSet.scope_code == code)
    if lock:
        statement = statement.with_for_update(read=True)
    return _process_set_rows(session, list(session.scalars(statement)))


def process_steps_by_set(session, ids):
    """按路线归属和步骤顺序读取已选工艺，避免加载同产品的其他路线。"""
    if not ids:
        return {}
    member = ProcessSetMember
    rows = session.execute(select(
        ProcessSet.id, ProcessSet.product_code, ProcessSet.department_code, member.process_code, member.inspection_after,
    ).join(member, member.process_set_id == ProcessSet.id).where(
        ProcessSet.id.in_(ids),
    ).order_by(ProcessSet.id, member.step_no))
    steps = defaultdict(dict)
    for set_id, product, department, code, inspection in rows:
        steps[set_id, product, department][code] = inspection
    return dict(steps)


def _process_set_rows(session, records):
    if not records:
        return []
    members = defaultdict(list)
    for member in session.scalars(select(ProcessSetMember).where(
        ProcessSetMember.process_set_id.in_([row.id for row in records]),
    ).order_by(ProcessSetMember.process_set_id, ProcessSetMember.step_no)):
        members[member.process_set_id].append({
            "process_code": member.process_code, "unit_price": member.unit_price,
            "inspection_after": member.inspection_after,
        })
    return [{
        "id": row.id, "set_version": row.set_version, "scope_kind": row.scope_kind,
        "scope_code": row.scope_code, "members": members[row.id],
    } for row in records]


def list_process_sets(session, department, scopes, processes, *, task_sets, keyword, before_id, limit):
    if not scopes:
        return {"data": [], "next_before_id": None}
    allowed = or_(*(and_(
        ProcessSet.scope_kind == kind, ProcessSet.scope_code == code,
        or_(processes.c.workshop_code.in_(shops), and_(kind == "group", code == "G-ASSEMBLY", processes.c.group_code == code)),
    ) for (kind, code), shops in scopes.items()))
    query = select(ProcessSet, Product.product_name, ProcessSet.id.in_(task_sets)).select_from(ProcessSet).join(
        Product, Product.code == ProcessSet.product_code,
    ).join(ProcessSetMember, ProcessSetMember.process_set_id == ProcessSet.id).join(
        processes, processes.c.code == ProcessSetMember.process_code,
    ).where(ProcessSet.department_code == department).group_by(
        ProcessSet.id, Product.product_name,
    ).having(func.bool_and(allowed))
    if before_id is not None:
        query = query.where(ProcessSet.id < before_id)
    if keyword:
        query = query.having(or_(
            ProcessSet.product_code.icontains(keyword, autoescape=True),
            Product.product_name.icontains(keyword, autoescape=True),
            ProcessSet.set_version.icontains(keyword, autoescape=True),
            func.bool_or(processes.c.name.icontains(keyword, autoescape=True)),
        ))
    rows = session.execute(query.order_by(ProcessSet.id.desc()).limit(limit + 1)).all()
    page = rows[:limit]
    data = _process_set_rows(session, [record for record, _, _ in page])
    for item, (record, name, used) in zip(data, page, strict=True):
        item.update(product_code=record.product_code, product_name=name, locked=used or system_process_set(record))
    return {"data": data, "next_before_id": data[-1]["id"] if len(rows) > limit else None}


def assembly_defaults(session, products, *, main_qc):
    """不同版本的装配后继可能不同，两种结尾各自复用不可变的默认路线。"""
    if not products:
        return {}
    version = "默认组装" if main_qc else "默认组装（自检）"

    def existing():
        return dict(session.execute(select(ProcessSet.product_code, ProcessSet.id).where(
            ProcessSet.product_code.in_(products), ProcessSet.scope_kind == "group",
            ProcessSet.scope_code == "G-ASSEMBLY", ProcessSet.set_version == version,
        )).all())

    routes = existing()
    missing = products - routes.keys()
    if missing:
        rows = [dict(product_code=product, department_code="assembly", scope_kind="group",
                     scope_code="G-ASSEMBLY", set_version=version) for product in sorted(missing)]
        created = dict(session.execute(insert(ProcessSet).values(rows).on_conflict_do_nothing().returning(
            ProcessSet.product_code, ProcessSet.id,
        )).all())
        if created:
            session.execute(insert(ProcessSetMember).values([
                dict(process_set_id=key, process_code="P-ASSEMBLY-01", unit_price=0, step_no=1,
                     inspection_after=None if main_qc else "self")
                for key in created.values()
            ]))
        routes.update(created)
        if len(created) != len(missing):
            routes = existing()
    return routes


def system_process_set(route):
    return route.scope_code == "G-ASSEMBLY" and route.set_version in {"默认组装", "默认组装（自检）"}


def lock_process_set_for_edit(session, product_code, set_id, payload):
    route = session.scalar(select(ProcessSet).where(
        ProcessSet.id == set_id, ProcessSet.product_code == product_code,
        ProcessSet.department_code == payload.department_code, ProcessSet.scope_kind == payload.scope_kind,
        ProcessSet.scope_code == payload.scope_code,
    ).with_for_update())
    if route is None:
        raise DomainError("process_set_missing", "找不到该工艺路线，请刷新后重试", status_code=404)
    if system_process_set(route):
        raise DomainError("process_set_reserved", "默认组装路线不能修改，请另存新版本", status_code=409)
    current = _process_set_rows(session, [route])[0]
    if route.set_version != payload.expected_version or current["members"] != [
        step.model_dump() for step in payload.expected_members
    ]:
        raise DomainError("process_set_changed", "路线已被修改，请刷新后重新编辑", status_code=409)
    return route


def update_process_set(session, route, payload):
    if system_process_set(payload):
        raise DomainError("process_set_reserved", "默认组装为系统版本，请填写其他版本名", path="set_version")
    if route.set_version != payload.set_version:
        duplicate = select(ProcessSet.id).where(
            ProcessSet.product_code == route.product_code, ProcessSet.scope_kind == route.scope_kind,
            ProcessSet.scope_code == route.scope_code, ProcessSet.set_version == payload.set_version,
        )
        if session.scalar(duplicate.exists().select()):
            raise DomainError("process_set_version_exists", "该路线版本已存在，请更换版本名", status_code=409)
        route.set_version = payload.set_version
    session.execute(delete(ProcessSetMember).where(ProcessSetMember.process_set_id == route.id))
    return _save_members(session, route.id, payload)


def create_process_set(session, product_code, payload):
    if system_process_set(payload):
        raise DomainError("process_set_reserved", "默认组装为系统版本，请填写其他版本名", path="set_version")
    set_id = session.scalar(insert(ProcessSet).values(
        product_code=product_code, department_code=payload.department_code, scope_kind=payload.scope_kind,
        scope_code=payload.scope_code, set_version=payload.set_version,
    ).on_conflict_do_nothing().returning(ProcessSet.id))
    if set_id is None:
        raise DomainError("process_set_version_exists", "该范围已配置此版本，请创建新版本", status_code=409)
    return _save_members(session, set_id, payload)


def _save_members(session, set_id, payload):
    members = [member.model_dump() for member in payload.members]
    session.add_all(
        ProcessSetMember(process_set_id=set_id, step_no=step, **member)
        for step, member in enumerate(members, start=1)
    )
    session.flush()
    return {"id": set_id, "set_version": payload.set_version, "scope_kind": payload.scope_kind,
            "scope_code": payload.scope_code, "members": members}


def read_material_entries(session, key):
    """Read formal receiving nodes directly from the version graph, without another catalog."""
    route = get_version_route(session, key)
    graph = read_route_graph(session, route)
    return {node.code: MaterialEntry(
        node.code, "finished" if node.operation_node_code == "OP-FINISHED" else "warehouse",
        route.id, node.code, None, None,
    ) for node in graph.nodes if node.operation_node_code in ENTRY_NODES | {"OP-BUY"}}


def lock_process_sets(session, set_ids):
    ids = {set_id for set_id in set_ids if set_id is not None}
    found = set(session.scalars(select(ProcessSet.id).where(
        ProcessSet.id.in_(ids),
    ).order_by(ProcessSet.id).with_for_update(read=True)))
    if found != ids:
        raise DomainError("process_set_missing", "工艺路线版本已变化，请刷新后重试", status_code=409)
