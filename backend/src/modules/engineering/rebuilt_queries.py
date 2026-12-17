"""Queries for the rebuilt engineering catalog and edition graph."""

from collections import defaultdict

from domain.edition_routes import AssemblyChild
from schemas.engineering_rebuilt import RouteGraphPayload
from sqlalchemy import Select, func, or_, select, tuple_
from sqlalchemy.orm import Session

from modules.engineering.persistence_rebuilt import (
    Product,
    ProductAssembly,
    ProductAssemblyBom,
    ProductEdition,
    ProductMapping,
    ProductPart,
    ProductPartBom,
    ProductRoute,
    ProductRouteEdge,
    ProductRouteNode,
)
from modules.errors import DomainError, product_not_found

type VersionKey = tuple[str, str]
type EditionKey = tuple[str, str, str]
type AssemblyBom = dict[str, tuple[AssemblyChild, ...]]


def version_filter(model, key: VersionKey):
    return model.product_code == key[0], model.version == key[1]


def get_edition(session: Session, key: EditionKey) -> ProductEdition:
    record = session.get(ProductEdition, key)
    if record is None:
        raise DomainError("edition_not_found", "工程版号不存在", status_code=404)
    return record


def get_edition_route(session: Session, key: EditionKey) -> ProductRoute:
    route = session.scalar(select(ProductRoute).where(*version_filter(ProductRoute, key[:2]), ProductRoute.edition == key[2]))
    if route is None:
        raise DomainError("edition_route_missing", "该版号缺少工艺路线", status_code=409)
    return route


def read_bom(session: Session, key: VersionKey):
    rows = session.execute(
        select(ProductPartBom, ProductPart.part_name)
        .join(ProductPart, (ProductPart.product_code == ProductPartBom.product_code) & (ProductPart.code == ProductPartBom.part_code))
        .where(*version_filter(ProductPartBom, key))
        .order_by(ProductPartBom.part_code)
    )
    return [
        {"part_code": row.part_code, "part_name": name, "usage_quantity": row.usage_quantity, "remark": row.remark}
        for row, name in rows
    ]


def read_assemblies(session: Session, key: VersionKey):
    return list(
        session.scalars(
            select(ProductAssembly).where(*version_filter(ProductAssembly, key)).order_by(ProductAssembly.code)
        )
    )


def read_assembly_lines(session: Session, key: VersionKey):
    return list(session.scalars(select(ProductAssemblyBom).where(*version_filter(ProductAssemblyBom, key))))


def read_assembly_bom(session: Session, key: VersionKey) -> tuple[dict[str, ProductAssembly], AssemblyBom]:
    assemblies = {row.code: row for row in read_assemblies(session, key)}
    if not assemblies:
        return {}, {}
    numbers = {row.id: number for number, row in assemblies.items()}
    children = defaultdict(list)
    for row in read_assembly_lines(session, key):
        item_code = row.part_code if row.child_kind == "part" else numbers[row.child_assembly_id]
        children[numbers[row.assembly_id]].append(AssemblyChild(row.child_kind, item_code, row.usage_quantity))
    bom = {
        number: tuple(sorted(children[number], key=lambda child: (child.kind, child.item_code)))
        for number in assemblies
    }
    return assemblies, bom


def _assembly_bom(session: Session, key: VersionKey):
    assemblies, bom = read_assembly_bom(session, key)
    return [
        {
            "assembly_code": number,
            "assembly_name": assembly.assembly_name,
            "components": [
                {"kind": child.kind, "item_code": child.item_code, "usage_quantity": child.usage_quantity}
                for child in bom[number]
            ],
        }
        for number, assembly in assemblies.items()
    ]


def routes_with_drafts(session: Session, key: VersionKey):
    return session.scalars(select(ProductRoute).where(
        *version_filter(ProductRoute, key), ProductRoute.draft_graph.is_not(None),
    ))


def read_route_graph(session: Session, route: ProductRoute) -> RouteGraphPayload:
    nodes = session.execute(
        select(ProductRouteNode, ProductAssembly.code)
        .outerjoin(ProductAssembly, ProductAssembly.id == ProductRouteNode.assembly_id)
        .where(ProductRouteNode.route_id == route.id)
        .order_by(ProductRouteNode.code)
    )
    edges = session.scalars(select(ProductRouteEdge).where(ProductRouteEdge.route_id == route.id).order_by(ProductRouteEdge.code))
    return RouteGraphPayload.model_validate(
        {
            "nodes": [
                {
                    "code": row.code,
                    "node_kind": row.node_kind,
                    "part_code": row.part_code,
                    "operation_node_code": row.operation_node_code,
                    "outsource_process": row.outsource_process,
                    "assembly_code": assembly_code,
                    "x": row.x,
                    "y": row.y,
                    "display": row.display,
                }
                for row, assembly_code in nodes
            ],
            "edges": [
                {
                    "code": row.code,
                    "source_node_code": row.source_node_code,
                    "target_node_code": row.target_node_code,
                    "display": row.display,
                }
                for row in edges
            ],
        }
    )


def list_customer_codes(session: Session, keys: set[VersionKey]):
    records = defaultdict(list)
    if keys:
        query = select(ProductMapping).where(
            tuple_(ProductMapping.product_code, ProductMapping.version).in_(sorted(keys))
        )
        for row in session.scalars(query.order_by(ProductMapping.customer_code, ProductMapping.customer_product_code)):
            records[(row.product_code, row.version)].append({"customer_code": row.customer_code, "customer_product_code": row.customer_product_code})
    return records


def _summary(product: Product, edition: ProductEdition, customer_codes: list[dict]):
    return {
        "product_code": product.code,
        "product_name": product.product_name,
        "version": edition.version,
        "edition": edition.edition,
        "state": edition.state,
        "revision": product.revision,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "customer_codes": customer_codes,
    }


def get_rebuilt_product(session: Session, product_code: str, version: str, edition: str, *, published_only: bool = False):
    product = session.get(Product, product_code)
    if product is None:
        raise product_not_found()
    key = product_code, version, edition
    version_key = product_code, version
    selected = get_edition(session, key)
    if published_only and selected.state != "published":
        raise DomainError("edition_not_found", "已发布的工程版号不存在", status_code=404)
    route = get_edition_route(session, key)
    draft = route.draft_graph if selected.state == "draft" else None
    return {
        "data": {
            **_summary(product, selected, list_customer_codes(session, {version_key})[version_key]),
            "bom_items": read_bom(session, version_key),
            "assembly_bom_items": _assembly_bom(session, version_key),
            "route": RouteGraphPayload.model_validate(draft["graph"]) if draft else read_route_graph(session, route),
            "draft_error": draft["message"] if draft else None,
        }
    }


def list_rebuilt_products(
    session: Session,
    *,
    search: str = "",
    matching_customers: Select | None = None,
    customer_code: str | None = None,
    offset: int = 0,
    limit: int = 50,
    published_only: bool = False,
    product_code: str | None = None,
    ascending: bool = False,
):
    code = select(ProductMapping.customer_code).where(
        ProductMapping.product_code == ProductEdition.product_code, ProductMapping.version == ProductEdition.version,
    )
    query = select(Product, ProductEdition).join(ProductEdition, ProductEdition.product_code == Product.code)
    if product_code is not None:
        query = query.where(Product.code == product_code)
    if customer_code is not None:
        code = code.where(ProductMapping.customer_code == customer_code)
        query = query.where(code.exists())
    if search:
        query = query.where(or_(
            Product.code.icontains(search, autoescape=True),
            Product.product_name.icontains(search, autoescape=True),
            ProductEdition.version.icontains(search, autoescape=True),
            ProductEdition.edition.icontains(search, autoescape=True),
            code.where(or_(
                ProductMapping.customer_code.in_(matching_customers) if matching_customers is not None else False,
                ProductMapping.customer_product_code.icontains(search, autoescape=True),
            )).exists(),
        ))
    if published_only:
        query = query.where(ProductEdition.state == "published")
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    updated = Product.updated_at.asc() if ascending else Product.updated_at.desc()
    rows = session.execute(
        query.order_by(updated, Product.code, ProductEdition.version, ProductEdition.edition)
        .offset(offset).limit(limit)
    ).all()
    codes = list_customer_codes(session, {(product.code, edition.version) for product, edition in rows})
    return {
        "data": [_summary(product, edition, codes[(product.code, edition.version)]) for product, edition in rows],
        "total": total,
    }


def list_rebuilt_editions(session: Session, product_code: str, *, published_only: bool = False):
    if session.get(Product, product_code) is None:
        raise product_not_found()
    query = select(ProductEdition).where(ProductEdition.product_code == product_code)
    if published_only:
        query = query.where(ProductEdition.state == "published")
    rows = session.scalars(query.order_by(ProductEdition.version, ProductEdition.edition))
    return {
        "data": [
            {"product_code": row.product_code, "version": row.version, "edition": row.edition, "state": row.state} for row in rows
        ]
    }


def search_rebuilt_customer_codes(session: Session, *, customer_code: str, keyword: str = "", limit: int = 50):
    query = select(ProductMapping, Product.product_name).join(
        Product, Product.code == ProductMapping.product_code
    ).where(ProductMapping.customer_code == customer_code)
    if keyword:
        query = query.where(or_(
            ProductMapping.customer_product_code.icontains(keyword, autoescape=True),
            ProductMapping.product_code.icontains(keyword, autoescape=True),
            Product.product_name.icontains(keyword, autoescape=True),
        ))
    rows = session.execute(query.order_by(ProductMapping.customer_product_code).limit(limit))
    return [
        {
            "customer_code": row.customer_code,
            "customer_product_code": row.customer_product_code,
            "product_code": row.product_code,
            "product_name": name,
            "version": row.version,
        }
        for row, name in rows
    ]
