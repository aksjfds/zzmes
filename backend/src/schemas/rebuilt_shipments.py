from datetime import datetime
from typing import Literal

from pydantic import Field

from schemas.customer_orders import OrderStatus
from schemas.rebuilt_materials import BusinessNo, MaterialDocumentRow, WarehouseSource
from schemas.rebuilt_plans import PlanContract, Quantity, RowId

ShipmentStatus = Literal["pending", "confirmed"]


class ShipmentCreateLine(PlanContract):
    order_item_id: RowId
    stock_in_warehouse_id: RowId
    quantity: Quantity


class ShipmentCreate(PlanContract):
    order_no: BusinessNo
    lines: list[ShipmentCreateLine] = Field(min_length=1, max_length=200)


class ShipmentLineSources(PlanContract):
    shipment_line_id: RowId
    sources: list[WarehouseSource] = Field(min_length=1, max_length=1000)


class ShipmentAction(PlanContract):
    action: Literal["confirm"]
    lines: list[ShipmentLineSources] = Field(min_length=1, max_length=200)


class ShipmentLineRow(PlanContract):
    id: int
    line_no: int
    order_line_no: int
    customer_product_code: str
    warehouse_name: str
    order_item_id: int
    product_code: str
    version: str
    edition: str
    stock_in_warehouse_id: int
    quantity: int


class ShipmentRow(PlanContract):
    order_status: OrderStatus
    no: str
    order_no: str
    customer_code: str
    customer_name: str
    sender_name: str | None
    state: ShipmentStatus
    created_at: datetime
    confirmed_at: datetime | None
    dispatched_at: datetime | None
    lines: list[ShipmentLineRow]


class ShipmentCard(ShipmentRow):
    document_type: Literal["sales_shipment"]


class HandoffListEnvelope(PlanContract):
    data: list[MaterialDocumentRow | ShipmentCard]
    total: int | None = None
    next_before_no: str | None


class ShipmentEnvelope(PlanContract):
    data: ShipmentRow


class ShipmentListEnvelope(PlanContract):
    data: list[ShipmentRow]
    total: int | None = None
    next_before_no: str | None
