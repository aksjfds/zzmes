from typing import Annotated

from authorization import require_any_permission
from domain.permissions import PLAN_VIEW, PRODUCT_ADD, PRODUCT_EDIT, PRODUCT_VIEW
from fastapi import APIRouter, Depends, Query, status
from modules.sales.api import create_customer, list_rebuilt_customers
from schemas.customers import (
    RebuiltCustomer,
    RebuiltCustomerEnvelope,
    RebuiltCustomerListEnvelope,
)

CustomerReader = Annotated[dict, Depends(require_any_permission(PRODUCT_VIEW, PLAN_VIEW, 'order:view'))]
CustomerWriter = Annotated[dict, Depends(require_any_permission(PRODUCT_ADD, PRODUCT_EDIT, csrf=True))]

rebuilt_router = APIRouter(prefix="/customers", tags=["customers"])


@rebuilt_router.get('', response_model=RebuiltCustomerListEnvelope)
def rebuilt_customer_list(
    *, _user: CustomerReader, keyword: Annotated[str | None, Query(max_length=200)] = None,
):
    return {'data': list_rebuilt_customers(keyword)}


@rebuilt_router.post('', response_model=RebuiltCustomerEnvelope, status_code=status.HTTP_201_CREATED)
def rebuilt_customer_create(payload: RebuiltCustomer, *, _user: CustomerWriter):
    return {'data': create_customer(payload.code, payload.name)}
