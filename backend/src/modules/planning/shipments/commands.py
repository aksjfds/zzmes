"""Sales facts and exact stock/order increments through the posting boundary."""

from collections import defaultdict
from dataclasses import dataclass

from domain import permissions as p
from domain.material_moves import FINISHED_WAREHOUSES, shipment_state
from domain.material_posting import (
    MaterialLine,
    PostingBatch,
    SourceTake,
    require_quantity,
)
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.materials.persistence import (
    SalesShipment,
    SalesShipmentItem,
    SalesShipmentLine,
)
from modules.planning.execution.facts import fact_values, found
from modules.planning.materials.facts import (
    material_outcome,
    require_warehouse_accesses,
    fifo_groups,
    warehouse_stocks,
)


@dataclass(frozen=True, slots=True)
class ShipmentBinding:
    order_no: str
    item_ids: tuple[int, ...]
    versions: frozenset[tuple[str, str, str]]

    @property
    def product_codes(self):
        return tuple(sorted({key[0] for key in self.versions}))


def require_sales_access(actor, *permissions):
    p.require_grant(actor.permissions, *permissions)
    if actor.actor_role != "business":
        raise DomainError("sales_actor_denied", "销售出库单由业务部创建", status_code=403)


def shipment_lines(session, number):
    return tuple(session.scalars(select(SalesShipmentLine).where(
        SalesShipmentLine.shipment_no == number,
    ).order_by(SalesShipmentLine.line_no)))


def discover_shipment(session, number):
    head = found(session, SalesShipment, number)
    lines = shipment_lines(session, number)
    return ShipmentBinding(head.order_no, tuple(sorted({line.order_item_id for line in lines})),
                           frozenset((line.product_code, line.finishing_code, line.version) for line in lines))


def _require_sale_stock(balance, stock, material_kind):
    if (balance.warehouse_code not in FINISHED_WAREHOUSES or balance.quality_status != "passed"
            or material_kind != "finished"):
        raise DomainError("sales_finished_stock_required", "销售只允许使用成品仓的合格厂编成品")


def validate_sale_lines(lines, stocks, order_items, material_kinds):
    products, totals, seen = {}, defaultdict(int), set()
    stock_totals = defaultdict(int)
    for line in lines:
        if line.order_item_id not in order_items:
            raise DomainError("sales_order_item_mismatch", "出库明细不属于本订单")
        pair = line.order_item_id, line.stock_in_warehouse_id
        if pair in seen:
            raise DomainError("sales_line_duplicate", "同一订单明细使用同一笔库存时，请合并为一行")
        seen.add(pair)
        balance, stock = stocks[line.stock_in_warehouse_id]
        key = stock.product_code, stock.finishing_code, stock.version
        _require_sale_stock(balance, stock, material_kinds[key].get(stock.item_code))
        if products.setdefault(line.order_item_id, stock.product_code) != stock.product_code:
            raise DomainError("sales_item_product_mixed", "同一订单明细只能划拨同一厂编的成品")
        totals[line.order_item_id] += line.quantity
        stock_totals[line.stock_in_warehouse_id] += line.quantity
        if stock_totals[line.stock_in_warehouse_id] > balance.quantity:
            raise DomainError("sales_stock_exceeded", "库存不足，请刷新库存", status_code=409)
    for item_id, quantity in totals.items():
        require_quantity(quantity)
        item = order_items[item_id]
        if item.delivered_quantity + quantity > item.quantity:
            raise DomainError("sales_order_exceeded", "累计销售数量超过客户订单数", status_code=409)
    return products, dict(totals)


def create_sales_shipment(session, journal, actor, payload, order, items, material_kinds):
    require_sales_access(actor, "sales:add")
    stocks = warehouse_stocks(session, [line.stock_in_warehouse_id for line in payload.lines])
    products, totals = validate_sale_lines(payload.lines, stocks, items, material_kinds)
    number = f"S-{journal.no}"
    journal.record("sales_shipment", number)
    session.add(SalesShipment(no=number, **fact_values(journal, actor), order_no=order.order_no,
                              customer_code=order.customer_code))
    session.flush()
    session.add_all([SalesShipmentItem(shipment_no=number, order_no=order.order_no, order_item_id=item_id,
                                      product_code=product_code)
                     for item_id, product_code in sorted(products.items())])
    session.flush()
    for index, line in enumerate(payload.lines, 1):
        _, stock = stocks[line.stock_in_warehouse_id]
        session.add(SalesShipmentLine(
            shipment_no=number, line_no=index, order_item_id=line.order_item_id,
            stock_in_warehouse_id=line.stock_in_warehouse_id, quantity=line.quantity,
            product_code=stock.product_code, finishing_code=stock.finishing_code, version=stock.version,
        ))
    session.flush()
    return material_outcome("sales_shipment", number, sum(totals.values()), "pending")


def confirm_sales_shipment(session, journal, actor, number, payload, items, material_kinds, delivery_locks):
    head = found(session, SalesShipment, number)
    if head.confirmed_at is not None:
        raise DomainError("shipment_already_confirmed", "销售出库单已确认，不能重复出库", status_code=409)
    lines = shipment_lines(session, number)
    stocks = warehouse_stocks(session, [line.stock_in_warehouse_id for line in lines])
    _, totals = validate_sale_lines(lines, stocks, items, material_kinds)
    require_warehouse_accesses(session, actor, {balance.warehouse_code for balance, _ in stocks.values()},
                               p.WAREHOUSE_SALE_CONFIRM)
    groups = fifo_groups(session, {
        line.id: (line.stock_in_warehouse_id, line.quantity) for line in lines
    })
    movements = []
    for line in lines:
        movements.extend(MaterialLine(source.ref, -source.quantity, (SourceTake(source.source, source.quantity),))
                         for source in groups[line.id])
    journal.record("sales_shipment", number)
    journal.post(PostingBatch(materials=tuple(movements), deliveries=tuple(sorted(totals.items()))),
                 delivery_locks=delivery_locks)
    milestone = actor.actor_id, journal.operated_at, journal.no
    head.confirmed_by, head.confirmed_at, head.confirmed_ledger_no = milestone
    head.dispatched_by, head.dispatched_at, head.dispatched_ledger_no = milestone
    return material_outcome("sales_shipment", number, sum(totals.values()), shipment_state(head))
