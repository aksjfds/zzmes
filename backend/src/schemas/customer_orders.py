from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from schemas.table_filters import TableFilters


OrderStatus = Literal["draft", "published", "cancelled", "completed", "closed"]


class OrderRevision(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_revision: int = Field(strict=True, gt=0)


class RebuiltOrderModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class RebuiltOrderItemCreate(RebuiltOrderModel):
    customer_product_code: str = Field(min_length=1, max_length=200)
    quantity: int = Field(strict=True, gt=0, le=9_007_199_254_740_991)
    note: str = Field(default='', max_length=1000)


class RebuiltOrderCreate(RebuiltOrderModel):
    customer_code: str = Field(min_length=1, max_length=200)
    no: str = Field(min_length=1, max_length=200)
    upstream_no: str | None = Field(default=None, max_length=200)
    order_date: date
    delivery_date: date
    note: str = Field(default='', max_length=1000)
    items: list[RebuiltOrderItemCreate] = Field(min_length=1, max_length=1000)

    @model_validator(mode='after')
    def valid_order(self):
        if self.upstream_no == '':
            self.upstream_no = None
        if self.delivery_date < self.order_date:
            raise ValueError('交货日期不能早于下单日期')
        return self


class OrderDraftUpdate(RebuiltOrderCreate):
    expected_revision: int = Field(strict=True, gt=0)


class RebuiltOrderFilters(TableFilters):
    page: int = Field(default=1, ge=1, le=100)
    page_size: int = Field(default=50, ge=1, le=200)
    include_total: bool = False
    order_no: str | None = Field(default=None, min_length=1, max_length=200)
    customer_product_code: str = Field(default='', max_length=200)
    order_date_from: date | None = None
    order_date_to: date | None = None
    delivery_date_from: date | None = None
    delivery_date_to: date | None = None
    status: OrderStatus | None = None

    @property
    def term(self) -> str:
        return self.search.strip()


class RebuiltOrderItemResponse(RebuiltOrderModel):
    id: int
    customer_product_code: str
    quantity: int
    note: str
    delivered_quantity: int


class RebuiltOrderResponse(RebuiltOrderModel):
    no: str
    upstream_no: str | None
    customer_code: str
    customer_name: str
    order_date: date
    delivery_date: date
    note: str
    created_by: int
    created_at: str
    closed_by: int | None
    closed_at: str | None
    status: OrderStatus
    revision: int
    items: list[RebuiltOrderItemResponse]


class RebuiltOrderEnvelope(RebuiltOrderModel):
    data: RebuiltOrderResponse


class RebuiltOrderListEnvelope(RebuiltOrderModel):
    data: list[RebuiltOrderResponse]
    total: int | None
