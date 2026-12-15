from typing import Annotated

from application import engineering_rebuilt as engineering
from authorization import CsrfUser, production_scope, require_any_permission
from domain import permissions as p
from fastapi import APIRouter, Depends, Query, status
from schemas.engineering_rebuilt import (
    CreateEditionPayload,
    CreateProcessingRouteInput,
    CreateProductPayload,
    CreateVersionPayload,
    EditionsEnvelope,
    EngineeringCustomerCodeSearchEnvelope,
    ProductDetailEnvelope,
    ProductListEnvelope,
    PublishEditionPayload,
    ReplaceBomPayload,
    ReplaceCustomerCodesPayload,
    SaveRoutePayload,
    UpdateAssemblyLabelsPayload,
    UpdateProductPayload,
)
from schemas.rebuilt_plans import ProcessingRouteData

rebuilt_router = APIRouter(prefix="/products", tags=["engineering-products"])

ProductNumber = Annotated[str, Query(min_length=1, max_length=200)]
Version = Annotated[str, Query(min_length=1, max_length=100)]
Edition = Annotated[str, Query(pattern=r"^[0-9]{2,}$", max_length=100)]
DesignViewer = Annotated[dict, Depends(require_any_permission(p.PRODUCT_VIEW, p.PLAN_VIEW))]
OrderProductReader = Annotated[dict, Depends(require_any_permission(p.PRODUCT_VIEW, p.PLAN_VIEW, "order:view"))]


@rebuilt_router.get("", response_model=ProductListEnvelope)
def list_products(
    *, user: DesignViewer, page: int = Query(1, ge=1, le=100), page_size: int = Query(50, ge=1, le=200),
    keyword: str = Query("", max_length=200), customer_code: str | None = Query(None, min_length=1, max_length=200),
):
    return engineering.list_products(
        search=keyword.strip(), customer_code=customer_code, offset=(page - 1) * page_size, limit=page_size,
        published_only=p.PRODUCT_VIEW not in user["permissions"],
    )


@rebuilt_router.get("/detail", response_model=ProductDetailEnvelope)
def product_detail(product_code: ProductNumber, version: Version, edition: Edition, *, user: DesignViewer):
    return engineering.get_product(
        product_code, version, edition, published_only=p.PRODUCT_VIEW not in user["permissions"],
    )


@rebuilt_router.get("/editions", response_model=EditionsEnvelope)
def list_editions(product_code: ProductNumber, *, user: DesignViewer):
    return engineering.list_editions(product_code, published_only=p.PRODUCT_VIEW not in user["permissions"])


@rebuilt_router.get("/customer-codes", response_model=EngineeringCustomerCodeSearchEnvelope)
def search_customer_codes(
    customer_code: Annotated[str, Query(min_length=1, max_length=200)],
    *, _user: OrderProductReader, keyword: str = Query("", max_length=200), limit: int = Query(50, ge=1, le=200),
):
    return {"data": engineering.search_customer_codes(customer_code=customer_code, keyword=keyword.strip(), limit=limit)}


@rebuilt_router.post("", response_model=ProductDetailEnvelope, status_code=status.HTTP_201_CREATED)
def create_product(payload: CreateProductPayload, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.PRODUCT_ADD)
    return engineering.create_product(payload)


@rebuilt_router.put("/detail", response_model=ProductDetailEnvelope)
def update_product(
    product_code: ProductNumber, version: Version, edition: Edition, payload: UpdateProductPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_EDIT)
    return engineering.update_product(product_code, version, edition, payload)


@rebuilt_router.post("/versions", response_model=ProductDetailEnvelope, status_code=status.HTTP_201_CREATED)
def create_version(product_code: ProductNumber, payload: CreateVersionPayload, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.PRODUCT_VERSION)
    return engineering.create_version(product_code, payload)


@rebuilt_router.post("/editions", response_model=ProductDetailEnvelope, status_code=status.HTTP_201_CREATED)
def create_edition(product_code: ProductNumber, version: Version, payload: CreateEditionPayload, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.PRODUCT_VERSION)
    return engineering.create_edition(product_code, version, payload)


@rebuilt_router.put("/customer-codes", response_model=ProductDetailEnvelope)
def replace_customer_codes(
    product_code: ProductNumber, version: Version, edition: Edition, payload: ReplaceCustomerCodesPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_EDIT)
    return engineering.replace_customer_codes(product_code, version, edition, payload)


@rebuilt_router.put("/bom", response_model=ProductDetailEnvelope)
def replace_bom(
    product_code: ProductNumber, version: Version, edition: Edition, payload: ReplaceBomPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_BOM)
    return engineering.replace_bom(product_code, version, edition, payload)


@rebuilt_router.put("/assembly-bom", response_model=ProductDetailEnvelope)
def update_assembly_labels(
    product_code: ProductNumber, version: Version, edition: Edition, payload: UpdateAssemblyLabelsPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_ASSEMBLY_BOM)
    return engineering.update_assembly_labels(product_code, version, edition, payload)


@rebuilt_router.put("/route", response_model=ProductDetailEnvelope)
def save_route(
    product_code: ProductNumber, version: Version, edition: Edition, payload: SaveRoutePayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_FLOW_EDIT)
    if payload.assembly_labels:
        p.require_grant(user["permissions"], p.PRODUCT_ASSEMBLY_BOM)
    return engineering.save_route(
        product_code, version, edition, payload, allow_custom_assembly_numbers=p.PRODUCT_ASSEMBLY_BOM in user["permissions"],
    )


@rebuilt_router.post("/editions/publish", response_model=ProductDetailEnvelope)
def publish_edition(
    product_code: ProductNumber, version: Version, edition: Edition, payload: PublishEditionPayload, *, user: CsrfUser,
):
    p.require_grant(user["permissions"], p.PRODUCT_VERSION_PUBLISH)
    return engineering.publish_edition(product_code, version, edition, payload)


@rebuilt_router.post("/processing-routes", response_model=ProcessingRouteData, status_code=status.HTTP_201_CREATED)
def create_processing_route(product_code: ProductNumber, payload: CreateProcessingRouteInput, *, user: CsrfUser):
    p.require_grant(user["permissions"], p.PRODUCT_FLOW_EDIT, p.GRIND_PROCESS_MANAGE)
    return engineering.configure_processing_route(product_code, payload, scope=production_scope(user))["data"]
