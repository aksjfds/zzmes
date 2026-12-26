from typing import Annotated, Literal

from application import engineering
from core.authorization import CsrfUser, CurrentUser, production_scope, require_any_permission
from domain import permissions as p
from domain.errors import DomainViolation
from fastapi import APIRouter, Depends, Query, status
from schemas.engineering import (
    CreateVersionPayload,
    CreateProcessSetInput,
    UpdateProcessSetInput,
    CreateProductPayload,
    CreateFinishingPayload,
    VersionsEnvelope,
    EngineeringCustomerCodeSearchEnvelope,
    ProductDetailEnvelope,
    ProductListEnvelope,
    PublishVersionPayload,
    ReplaceBomPayload,
    ReplaceCustomerCodesPayload,
    RouteProcessChoices,
    RouteScopeChoice,
    SaveRoutePayload,
    UpdateAssemblyLabelsPayload,
    UpdateProductPayload,
)
from schemas.plans import ProcessSetCatalogEnvelope, ProcessSetData

router = APIRouter(prefix="/products", tags=["engineering-products"])

ProductNumber = Annotated[str, Query(min_length=1, max_length=200)]
FinishingCode = Annotated[str, Query(min_length=1, max_length=100)]
Version = Annotated[str, Query(pattern=r"^[0-9]{2,}$", max_length=100)]
DesignViewer = Annotated[dict, Depends(require_any_permission(p.PRODUCT_VIEW, p.PLAN_VIEW, p.PREPARATION_VIEW))]
OrderProductReader = Annotated[dict, Depends(require_any_permission(p.PRODUCT_VIEW, p.PLAN_VIEW, p.PREPARATION_VIEW, "order:view"))]


@router.get("", response_model=ProductListEnvelope)
def list_products(
    *, user: DesignViewer, page: int = Query(1, ge=1, le=100), page_size: int = Query(50, ge=1, le=200),
    keyword: str = Query("", max_length=200), customer_code: str | None = Query(None, min_length=1, max_length=200),
    product_code: str | None = Query(None, min_length=1, max_length=200),
    sort_order: Literal["ascending", "descending"] = "descending",
    published_only: bool = False,
):
    return engineering.list_products(
        search=keyword.strip(), customer_code=customer_code, offset=(page - 1) * page_size, limit=page_size,
        product_code=product_code, ascending=sort_order == "ascending",
        published_only=published_only or p.PRODUCT_VIEW not in user["permissions"],
    )


@router.get("/detail", response_model=ProductDetailEnvelope)
def product_detail(product_code: ProductNumber, finishing_code: FinishingCode, version: Version, *, user: DesignViewer):
    return engineering.get_product(
        product_code, finishing_code, version, published_only=p.PRODUCT_VIEW not in user["permissions"],
    )


@router.get("/versions", response_model=VersionsEnvelope)
def list_versions(product_code: ProductNumber, *, user: DesignViewer):
    return engineering.list_versions(product_code, published_only=p.PRODUCT_VIEW not in user["permissions"])


@router.get("/customer-codes", response_model=EngineeringCustomerCodeSearchEnvelope)
def search_customer_codes(
    customer_code: Annotated[str, Query(min_length=1, max_length=200)],
    *, _user: OrderProductReader, keyword: str = Query("", max_length=200), limit: int = Query(50, ge=1, le=200),
):
    return {"data": engineering.search_customer_codes(customer_code=customer_code, keyword=keyword.strip(), limit=limit)}


@router.post("", response_model=ProductDetailEnvelope, status_code=status.HTTP_201_CREATED)
def create_product(payload: CreateProductPayload, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.PRODUCT_ADD)
    return engineering.create_product(payload)


@router.put("/detail", response_model=ProductDetailEnvelope)
def update_product(
    product_code: ProductNumber, finishing_code: FinishingCode, version: Version, payload: UpdateProductPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_EDIT)
    return engineering.update_product(product_code, finishing_code, version, payload)


@router.post("/finishings", response_model=ProductDetailEnvelope, status_code=status.HTTP_201_CREATED)
def create_finishing(product_code: ProductNumber, payload: CreateFinishingPayload, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.PRODUCT_FINISHING)
    return engineering.create_finishing(product_code, payload)


@router.post("/versions", response_model=ProductDetailEnvelope, status_code=status.HTTP_201_CREATED)
def create_version(product_code: ProductNumber, finishing_code: FinishingCode, payload: CreateVersionPayload, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.PRODUCT_VERSION)
    return engineering.create_version(product_code, finishing_code, payload)


@router.put("/customer-codes", response_model=ProductDetailEnvelope)
def replace_customer_codes(
    product_code: ProductNumber, finishing_code: FinishingCode, version: Version, payload: ReplaceCustomerCodesPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_CODES)
    return engineering.replace_customer_codes(product_code, finishing_code, version, payload)


@router.put("/bom", response_model=ProductDetailEnvelope)
def replace_bom(
    product_code: ProductNumber, finishing_code: FinishingCode, version: Version, payload: ReplaceBomPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_BOM)
    return engineering.replace_bom(product_code, finishing_code, version, payload)


@router.put("/assembly-bom", response_model=ProductDetailEnvelope)
def update_assembly_labels(
    product_code: ProductNumber, finishing_code: FinishingCode, version: Version, payload: UpdateAssemblyLabelsPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_ASSEMBLY_BOM)
    return engineering.update_assembly_labels(product_code, finishing_code, version, payload)


@router.put("/route", response_model=ProductDetailEnvelope)
def save_route(
    product_code: ProductNumber, finishing_code: FinishingCode, version: Version, payload: SaveRoutePayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_FLOW_EDIT)
    if payload.assembly_labels:
        p.require_grant(user["permissions"], p.PRODUCT_ASSEMBLY_BOM)
    return engineering.save_route(
        product_code, finishing_code, version, payload, allow_custom_assembly_numbers=p.PRODUCT_ASSEMBLY_BOM in user["permissions"],
    )


@router.post("/versions/publish", response_model=ProductDetailEnvelope)
def publish_version(
    product_code: ProductNumber, finishing_code: FinishingCode, version: Version, payload: PublishVersionPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_VERSION_PUBLISH)
    return engineering.publish_version(product_code, finishing_code, version, payload)


def _route_scope(user: CurrentUser):
    p.require_grant(user["permissions"], p.ROUTE_VIEW, p.ROUTE_CREATE)
    scope = production_scope(user)
    if not scope or scope in {"qc", "warehouse"} or user["role"] != "production":
        raise DomainViolation("process_set_scope_denied", "当前部门无权查看工艺路线", status_code=403)
    return scope


def _process_picker_scope(user: CurrentUser):
    p.require_grant(user["permissions"], p.ROUTE_CREATE)
    return _route_scope(user)


@router.get("/process-sets", response_model=ProcessSetCatalogEnvelope)
def process_set_catalog(
    *, user: CurrentUser, keyword: str = Query("", max_length=200),
    before_id: int | None = Query(None, gt=0, le=9_223_372_036_854_775_807),
):
    p.require_grant(user["permissions"], p.ROUTE_VIEW)
    return engineering.process_set_catalog(_route_scope(user), keyword=keyword.strip(), before_id=before_id)


@router.get("/process-sets/scopes", response_model=list[RouteScopeChoice])
def route_scopes(scope=Depends(_route_scope)):
    return engineering.process_set_scopes(scope)


@router.get("/process-sets/next-operations", response_model=list[str])
def next_operations(*, product_code: ProductNumber, scope_kind: Literal["department", "group"],
                    scope_code: str = Query(min_length=1, max_length=100), scope=Depends(_process_picker_scope)):
    return engineering.process_set_next_operations(scope, product_code.strip(), scope_kind, scope_code)


@router.get("/process-sets/processes", response_model=RouteProcessChoices)
def route_processes(*, scope_kind: Literal["department", "group"], scope_code: str = Query(min_length=1, max_length=100),
                    scope=Depends(_process_picker_scope), keyword: str = Query("", max_length=100),
                    after_code: str | None = Query(None, min_length=1, max_length=100)):
    return engineering.process_set_processes(
        scope, scope_kind=scope_kind, scope_code=scope_code,
        keyword=keyword.strip(), after_code=after_code, limit=50,
    )


@router.post("/process-sets", response_model=ProcessSetData, status_code=status.HTTP_201_CREATED)
def create_process_set(product_code: ProductNumber, payload: CreateProcessSetInput, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.PRODUCT_ROUTE_CREATE, p.ROUTE_CREATE)
    return engineering.configure_process_set(product_code, payload, scope=production_scope(user))["data"]


@router.put("/process-sets/{set_id}", response_model=ProcessSetData)
def edit_process_set(set_id: int, product_code: ProductNumber, payload: UpdateProcessSetInput, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.ROUTE_CREATE)
    return engineering.configure_process_set(product_code, payload, scope=_route_scope(user), set_id=set_id)["data"]
