from datetime import datetime
from typing import Literal

from pydantic import Field

from schemas.rebuilt_materials import BusinessNo, WarehouseSource
from schemas.rebuilt_plans import PlanContract, Quantity, RowId

ShipmentStatus = Literal["pending", "confirmed", "dispatched"]


class ShipmentCreateLine(PlanContract):
    order_item_id: RowId
    stock_in_warehouse_id: RowId
    quantity: Quantity


class ShipmentCreate(PlanContract):
    order_no: BusinessNo
    sender_name: BusinessNo
    lines: list[ShipmentCreateLine] = Field(min_length=1, max_length=200)


class ShipmentLineSources(PlanContract):
    shipment_line_id: RowId
    sources: list[WarehouseSource] = Field(min_length=1, max_length=1000)


class ShipmentAction(PlanContract):
    action: Literal["confirm", "dispatch"]
    lines: list[ShipmentLineSources] = Field(default_factory=list, max_length=200)


class ShipmentLineRow(PlanContract):
    id: int
    line_no: int
    order_item_id: int
    product_code: str
    version: str
    edition: str
    stock_in_warehouse_id: int
    quantity: int


class ShipmentRow(PlanContract):
    no: str
    order_no: str
    customer_code: str
    sender_name: str
    state: ShipmentStatus
    created_at: datetime
    confirmed_at: datetime | None
    dispatched_at: datetime | None
    lines: list[ShipmentLineRow]


class ShipmentEnvelope(PlanContract):
    data: ShipmentRow


class ShipmentListEnvelope(PlanContract):
    data: list[ShipmentRow]
    next_before_no: str | None
