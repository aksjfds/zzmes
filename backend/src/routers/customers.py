from typing import Annotated

from authorization import require_any_permission
from domain.permissions import CUSTOMER_ADD, PLAN_VIEW, PREPARATION_VIEW, PRODUCT_VIEW
from fastapi import APIRouter, Depends, Query, status
from modules.sales.api import create_customer, list_rebuilt_customers
from schemas.customers import (
    CustomerCreate,
    RebuiltCustomerEnvelope,
    RebuiltCustomerListEnvelope,
)

CustomerReader = Annotated[dict, Depends(require_any_permission(PRODUCT_VIEW, PLAN_VIEW, PREPARATION_VIEW, 'order:view'))]
CustomerWriter = Annotated[dict, Depends(require_any_permission(CUSTOMER_ADD, csrf=True))]

rebuilt_router = APIRouter(prefix="/customers", tags=["customers"])


@rebuilt_router.get('', response_model=RebuiltCustomerListEnvelope)
def rebuilt_customer_list(
    *, _user: CustomerReader, keyword: Annotated[str | None, Query(max_length=200)] = None,
):
    return {'data': list_rebuilt_customers(keyword)}


@rebuilt_router.post('', response_model=RebuiltCustomerEnvelope, status_code=status.HTTP_201_CREATED)
def rebuilt_customer_create(payload: CustomerCreate, *, _user: CustomerWriter):
    return {'data': create_customer(payload.code, payload.name)}
