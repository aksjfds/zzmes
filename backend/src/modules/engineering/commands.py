"""Transactions on the rebuilt engineering product and its shared finishing_code data."""

from collections.abc import Callable
from datetime import UTC, datetime

from schemas.engineering import (
    BomItemPayload,
    CreateVersionPayload,
    CreateProductPayload,
    CreateFinishingPayload,
    ProductMappingPayload,
    ReplaceBomPayload,
    ReplaceCustomerCodesPayload,
    RouteGraphPayload,
    UpdateProductPayload,
)
from sqlalchemy import delete, select, tuple_
from sqlalchemy.orm import Session

from modules.engineering.persistence import (
    Product,
    ProductAssembly,
    ProductAssemblyBom,
    ProductVersion,
    ProductMapping,
    ProductMaterial,
    ProductPart,
    ProductPartBom,
    ProductRoute,
    ProductRouteEdge,
    ProductRouteNode,
    ProductFinishing,
)
from modules.engineering.queries import (
    FinishingKey,
    get_version,
    get_version_route,
    get_rebuilt_product,
    read_assemblies,
    read_assembly_lines,
    read_route_graph,
    routes_with_drafts,
    finishing_filter,
)
from modules.errors import DomainError, product_not_found

type FinishingInUse = Callable[[str, str], bool]
type MissingCustomerCodes = Callable[[set[str]], set[str]]


def lock_product(session: Session, product_code: str, *, expected_revision: int | None = None) -> Product:
    record = session.get(Product, product_code, with_for_update=True, populate_existing=True)
    if record is None:
        raise product_not_found()
    if expected_revision is not None and record.revision != expected_revision:
        raise DomainError("product_revision_conflict", "工程资料已被更新，请刷新后重试", status_code=409)
    return record


def lock_rebuilt_product(session: Session, product_code: str, *, shared=False) -> None:
    if not shared:
        lock_product(session, product_code)
        return
    if session.get(Product, product_code, with_for_update={'read': True}, populate_existing=True) is None:
        raise product_not_found()


def touch_product(session: Session, product: Product) -> None:
    product.revision += 1
    product.updated_at = datetime.now(UTC)
    session.flush()


def has_published_version(session: Session, key: FinishingKey) -> bool:
    return bool(session.scalar(select(
        select(ProductVersion).where(*finishing_filter(ProductVersion, key), ProductVersion.state == "published").exists()
    )))


def require_unlocked_finishing(key: FinishingKey, finishing_in_use: FinishingInUse) -> None:
    if finishing_in_use(*key):
        raise DomainError("finishing_bom_locked", "该表面效果编号已被计划、库存或交接引用，不能修改共享 BOM", status_code=409)


def _insert_version(session: Session, key: FinishingKey, version: str) -> ProductRoute:
    if session.get(ProductVersion, (*key, version)) is not None:
        raise DomainError("version_exists", "该表面效果编号下的版本已存在", status_code=409)
    session.add(ProductVersion(product_code=key[0], finishing_code=key[1], version=version, state="draft"))
    session.flush()
    route = ProductRoute(product_code=key[0], finishing_code=key[1], version=version)
    session.add(route)
    session.flush()
    return route


def _new_finishing(session: Session, key: FinishingKey, name: str) -> None:
    if session.get(ProductFinishing, key) is not None:
        raise DomainError("finishing_exists", "该厂编下的表面效果编号已存在", status_code=409)
    session.add(ProductFinishing(product_code=key[0], finishing_code=key[1], finishing_name=name))
    session.flush()
    session.add(ProductMaterial(product_code=key[0], finishing_code=key[1], item_code=key[0], item_kind="finished"))


def _part_bom_items(product_code: str, items: list[BomItemPayload]):
    records = {item.part_code: item for item in items}
    if len(records) != len(items):
        raise DomainError("duplicate_bom_part", "同一配件只能出现一次", path="bom_items")
    if product_code in records:
        raise DomainError("part_number_conflict", "配件厂编不能与成品厂编相同", path="bom_items", element_id=product_code)
    return records


def _save_part_rows(session: Session, product_code: str, items: dict[str, BomItemPayload]) -> None:
    if not items:
        return
    current = {
        row.code: row for row in session.scalars(
            select(ProductPart).where(ProductPart.product_code == product_code, ProductPart.code.in_(sorted(items)))
        )
    }
    for part_code, item in items.items():
        if part_code in current:
            current[part_code].part_name = item.part_name
        else:
            session.add(ProductPart(product_code=product_code, code=part_code, part_name=item.part_name))
    session.flush()


def _add_part_bom(session: Session, key: FinishingKey, items: list[BomItemPayload]) -> None:
    session.add_all(ProductPartBom(
        product_code=key[0], finishing_code=key[1], part_code=item.part_code, usage_quantity=item.usage_quantity, remark=item.remark,
    ) for item in items)
    session.flush()
    session.add_all(
        ProductMaterial(product_code=key[0], finishing_code=key[1], item_code=item.part_code, item_kind="part") for item in items
    )


def _customer_code_keys(codes: list[ProductMappingPayload]):
    keys = {(item.customer_code, item.customer_product_code) for item in codes}
    if len(keys) != len(codes):
        raise DomainError("duplicate_customer_code", "同一客户的客编不能重复", path="customer_codes")
    return keys


def _replace_customer_codes(
    session: Session, key: FinishingKey, codes: list[ProductMappingPayload], missing_customer_codes: MissingCustomerCodes,
) -> bool:
    requested = _customer_code_keys(codes)
    existing = {
        (row.customer_code, row.customer_product_code)
        for row in session.scalars(select(ProductMapping).where(*finishing_filter(ProductMapping, key)))
    }
    if requested == existing:
        return False
    added = requested - existing
    missing = missing_customer_codes({customer_code for customer_code, _ in added}) if added else set()
    if missing:
        raise DomainError("invalid_customer", "所选客户不存在，请重新选择", path="customer_codes")
    primary_keys = tuple_(ProductMapping.customer_code, ProductMapping.customer_product_code)
    if added:
        conflict = session.scalar(select(ProductMapping.customer_product_code).where(primary_keys.in_(sorted(added))).limit(1))
        if conflict is not None:
            raise DomainError("customer_code_in_use", "该客编已对应其他产品或表面效果", status_code=409,
                              path="customer_codes", element_id=conflict)
    removed = existing - requested
    if removed:
        session.execute(delete(ProductMapping).where(primary_keys.in_(sorted(removed))))
    session.add_all(
        ProductMapping(product_code=key[0], finishing_code=key[1], customer_code=customer_code, customer_product_code=code)
        for customer_code, code in sorted(added)
    )
    return True


def create_rebuilt_product(session: Session, payload: CreateProductPayload, *, missing_customer_codes: MissingCustomerCodes):
    key = payload.product_code, payload.finishing_code
    parts = _part_bom_items(key[0], payload.bom_items)
    if session.get(Product, key[0]) is not None:
        raise DomainError("product_number_exists", "产品厂编已存在", status_code=409)
    session.add(Product(code=key[0], product_name=payload.product_name))
    session.flush()
    _new_finishing(session, key, payload.finishing_name)
    _save_part_rows(session, key[0], parts)
    _add_part_bom(session, key, payload.bom_items)
    _replace_customer_codes(session, key, payload.customer_codes, missing_customer_codes)
    _insert_version(session, key, payload.version)
    return get_rebuilt_product(session, *key, payload.version)


def update_rebuilt_product(
    session: Session, product_code: str, finishing_code: str, version: str, payload: UpdateProductPayload,
    *, product_in_use: Callable[[str], bool],
):
    product = lock_product(session, product_code, expected_revision=payload.expected_revision)
    get_version(session, (product_code, finishing_code, version))
    finishing = session.get(ProductFinishing, (product_code, finishing_code))
    if product.product_name != payload.product_name or finishing.finishing_name != payload.finishing_name:
        if product_in_use(product_code):
            raise DomainError("product_info_locked", "工程产品已被计划、库存或交接引用，不能修改基础信息", status_code=409)
        product.product_name = payload.product_name
        finishing.finishing_name = payload.finishing_name
        touch_product(session, product)
    return get_rebuilt_product(session, product_code, finishing_code, version)


def replace_rebuilt_customer_codes(
    session: Session, product_code: str, finishing_code: str, version: str, payload: ReplaceCustomerCodesPayload,
    *, missing_customer_codes: MissingCustomerCodes,
):
    product = lock_product(session, product_code, expected_revision=payload.expected_revision)
    get_version(session, (product_code, finishing_code, version))
    if _replace_customer_codes(session, (product_code, finishing_code), payload.customer_codes, missing_customer_codes):
        touch_product(session, product)
    return get_rebuilt_product(session, product_code, finishing_code, version)


def _prevent_part_changes_in_other_finishings(
    session: Session, key: FinishingKey, renamed: set[str], finishing_in_use: FinishingInUse,
) -> None:
    if renamed:
        related = session.scalars(select(ProductPartBom.finishing_code).where(
            ProductPartBom.product_code == key[0], ProductPartBom.finishing_code != key[1], ProductPartBom.part_code.in_(renamed),
        ).distinct()).all()
        for finishing_code in related:
            require_unlocked_finishing((key[0], finishing_code), finishing_in_use)


def _prevent_referenced_part_removal(session: Session, key: FinishingKey, removed: set[str]) -> None:
    if removed:
        part = session.scalar(
            select(ProductRouteNode.part_code).join(ProductRoute, ProductRoute.id == ProductRouteNode.route_id)
            .where(*finishing_filter(ProductRoute, key), ProductRouteNode.part_code.in_(removed)).limit(1)
        )
        if part is None:
            part = next((
                node["part_code"] for route in routes_with_drafts(session, key)
                for node in route.draft_graph["graph"]["nodes"] if node.get("part_code") in removed
            ), None)
        if part is not None:
            raise DomainError("bom_part_used_in_route", "配件仍在该表面效果编号的路线中使用", status_code=409,
                              path="bom_items", element_id=part)


def replace_rebuilt_bom(
    session: Session, product_code: str, finishing_code: str, version: str, payload: ReplaceBomPayload,
    *, finishing_in_use: FinishingInUse,
):
    product = lock_product(session, product_code, expected_revision=payload.expected_revision)
    key = product_code, finishing_code
    get_version(session, (*key, version))
    items = _part_bom_items(product_code, payload.bom_items)
    original = {
        row.part_code: (row, part_name)
        for row, part_name in session.execute(
            select(ProductPartBom, ProductPart.part_name)
            .join(ProductPart, (ProductPart.product_code == ProductPartBom.product_code)
                  & (ProductPart.code == ProductPartBom.part_code))
            .where(*finishing_filter(ProductPartBom, key))
        )
    }
    common = items.keys() & original.keys()
    added, removed = items.keys() - original.keys(), original.keys() - items.keys()
    changed_usage = {part for part in common if items[part].usage_quantity != original[part][0].usage_quantity}
    renamed = {part for part in common if items[part].part_name != original[part][1]}
    noted = {part for part in common if items[part].remark != original[part][0].remark}
    if added or removed or changed_usage or renamed or noted:
        require_unlocked_finishing(key, finishing_in_use)
        if (added or removed or changed_usage) and has_published_version(session, key):
            raise DomainError("published_finishing_bom", "该表面效果编号下已有版本发布，请创建新表面效果以调整 BOM 结构", status_code=409)
        _prevent_referenced_part_removal(session, key, removed)
        if added:
            renamed.update(_check_new_part_numbers(session, key, items, added))
        _prevent_part_changes_in_other_finishings(session, key, renamed, finishing_in_use)
        _save_part_rows(session, product_code, {part: items[part] for part in added | renamed})
        _replace_part_bom_rows(session, key, items, original, removed, changed_usage)
        touch_product(session, product)
    return get_rebuilt_product(session, *key, version)


def _check_new_part_numbers(session: Session, key: FinishingKey, items: dict[str, BomItemPayload], added: set[str]) -> set[str]:
    collision = session.scalar(select(ProductAssembly.code).where(
        *finishing_filter(ProductAssembly, key), ProductAssembly.code.in_(sorted(added)),
    ).limit(1))
    if collision is not None:
        raise DomainError("part_number_conflict", "配件厂编不能与该表面效果编号下的装配体厂编相同",
                          path="bom_items", element_id=collision)
    global_parts = session.execute(select(ProductPart.code, ProductPart.part_name).where(
        ProductPart.product_code == key[0], ProductPart.code.in_(sorted(added)),
    ))
    return {part for part, name in global_parts if items[part].part_name != name}


def _replace_part_bom_rows(
    session: Session, key: FinishingKey, items: dict[str, BomItemPayload], original, removed: set[str], changed_usage: set[str],
) -> None:
    changed_parts = changed_usage | removed
    dependent = session.scalars(select(ProductAssemblyBom).where(
        *finishing_filter(ProductAssemblyBom, key), ProductAssemblyBom.part_code.in_(sorted(changed_parts)),
    )).all() if changed_parts else []
    if dependent:
        session.execute(delete(ProductAssemblyBom).where(ProductAssemblyBom.id.in_([row.id for row in dependent])))
    if removed:
        session.execute(delete(ProductMaterial).where(
            *finishing_filter(ProductMaterial, key), ProductMaterial.item_code.in_(removed),
        ))
        session.execute(delete(ProductPartBom).where(*finishing_filter(ProductPartBom, key), ProductPartBom.part_code.in_(removed)))
    for part in items.keys() & original.keys():
        original[part][0].usage_quantity = items[part].usage_quantity
        original[part][0].remark = items[part].remark
    session.flush()
    if added := items.keys() - original.keys():
        _add_part_bom(session, key, [items[part] for part in sorted(added)])
    session.add_all(
        ProductAssemblyBom(
            product_code=key[0], finishing_code=key[1], assembly_id=row.assembly_id, child_kind="part",
            part_code=row.part_code, usage_quantity=items[row.part_code].usage_quantity,
        )
        for row in dependent if row.part_code in changed_usage
    )


def create_rebuilt_finishing(session: Session, product_code: str, payload: CreateFinishingPayload):
    product = lock_product(session, product_code, expected_revision=payload.expected_revision)
    key = product_code, payload.finishing_code
    source_key = product_code, payload.source_finishing_code
    source_version_key = (*source_key, payload.source_version)
    get_version(session, source_version_key)
    source_route = get_version_route(session, source_version_key)
    _new_finishing(session, key, payload.finishing_name)
    source_parts = session.scalars(select(ProductPartBom).where(*finishing_filter(ProductPartBom, source_key))).all()
    session.add_all(ProductPartBom(
        product_code=product_code, finishing_code=key[1], part_code=row.part_code, usage_quantity=row.usage_quantity, remark=row.remark,
    ) for row in source_parts)
    session.flush()
    session.add_all(
        ProductMaterial(product_code=product_code, finishing_code=key[1], item_code=row.part_code, item_kind="part") for row in source_parts
    )
    assemblies = _copy_assemblies(session, source_key, key)
    new_route = _insert_version(session, key, payload.version)
    new_route.draft_graph = source_route.draft_graph
    insert_route_graph(session, new_route, read_route_graph(session, source_route), assemblies)
    touch_product(session, product)
    return get_rebuilt_product(session, *key, payload.version)


def _copy_assemblies(session: Session, source: FinishingKey, target: FinishingKey) -> dict[str, ProductAssembly]:
    remapped = {
        row.id: ProductAssembly(product_code=target[0], finishing_code=target[1], code=row.code,
                               assembly_name=row.assembly_name, remark=row.remark)
        for row in read_assemblies(session, source)
    }
    session.add_all(remapped.values())
    session.flush()
    session.add_all(
        ProductMaterial(product_code=target[0], finishing_code=target[1], item_code=row.code, item_kind="assembly")
        for row in remapped.values()
    )
    session.add_all(
        ProductAssemblyBom(
            product_code=target[0], finishing_code=target[1], assembly_id=remapped[row.assembly_id].id,
            child_kind=row.child_kind, part_code=row.part_code,
            child_assembly_id=remapped[row.child_assembly_id].id if row.child_assembly_id is not None else None,
            usage_quantity=row.usage_quantity,
        )
        for row in read_assembly_lines(session, source)
    )
    return {row.code: row for row in remapped.values()}


def create_rebuilt_version(session: Session, product_code: str, finishing_code: str, payload: CreateVersionPayload):
    product = lock_product(session, product_code, expected_revision=payload.expected_revision)
    key = product_code, finishing_code
    if session.get(ProductFinishing, key) is None:
        raise DomainError("finishing_not_found", "表面效果不存在", status_code=404)
    source_route = None
    if payload.source_version is not None:
        source_key = (*key, payload.source_version)
        get_version(session, source_key)
        source_route = get_version_route(session, source_key)
    route = _insert_version(session, key, payload.version)
    if source_route is not None:
        assemblies = {row.code: row for row in read_assemblies(session, key)}
        route.draft_graph = source_route.draft_graph
        insert_route_graph(session, route, read_route_graph(session, source_route), assemblies)
    touch_product(session, product)
    return get_rebuilt_product(session, *key, payload.version)


def insert_route_graph(
    session: Session, route: ProductRoute, graph: RouteGraphPayload, assemblies: dict[str, ProductAssembly],
) -> None:
    session.add_all(
        ProductRouteNode(
            route_id=route.id, product_code=route.product_code, finishing_code=route.finishing_code, code=node.code,
            node_kind=node.node_kind, part_code=node.part_code, operation_node_code=node.operation_node_code,
            outsource_process=node.outsource_process,
            assembly_id=assemblies[node.assembly_code].id if node.assembly_code is not None else None,
            x=node.x, y=node.y, display=node.display.model_dump(mode="json", exclude_none=True),
        )
        for node in graph.nodes
    )
    session.flush()
    session.add_all(
        ProductRouteEdge(
            route_id=route.id, code=edge.code, source_node_code=edge.source_node_code, target_node_code=edge.target_node_code,
            display=edge.display.model_dump(mode="json", exclude_none=True),
        )
        for edge in graph.edges
    )
    session.flush()
