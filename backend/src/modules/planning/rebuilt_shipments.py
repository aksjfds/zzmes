"""Sales facts and exact stock/order increments through the posting boundary."""

from collections import defaultdict
from dataclasses import dataclass

from domain import permissions as p
from domain.material_handoffs import FINISHED_WAREHOUSES, require_totals, shipment_state
from domain.material_posting import (
    MaterialLine,
    PostingBatch,
    SourceTake,
    require_quantity,
)
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import (
    SalesShipment,
    SalesShipmentItem,
    SalesShipmentLine,
)
from modules.planning.rebuilt_execution_facts import fact_values, found
from modules.planning.rebuilt_material_facts import (
    material_outcome,
    require_warehouse_access,
    warehouse_source_groups,
    warehouse_stocks,
)


@dataclass(frozen=True, slots=True)
class ShipmentBinding:
    order_no: str
    item_ids: tuple[int, ...]
    product_codes: tuple[str, ...]


def require_sales_access(actor, *permissions):
    p.require_grant(actor.permissions, *permissions)
    if actor.actor_role != "business" or actor.position == "worker":
        raise DomainError("sales_actor_denied", "销售开票由业务部门办理", status_code=403)


def shipment_lines(session, number):
    return tuple(session.scalars(select(SalesShipmentLine).where(
        SalesShipmentLine.shipment_no == number,
    ).order_by(SalesShipmentLine.line_no)))


def discover_shipment(session, number):
    head = found(session, SalesShipment, number)
    lines = shipment_lines(session, number)
    return ShipmentBinding(head.order_no, tuple(sorted({line.order_item_id for line in lines})),
                           tuple(sorted({line.product_code for line in lines})))


def _require_sale_stock(balance, stock, material_kind):
    if (balance.warehouse_code not in FINISHED_WAREHOUSES or balance.quality_status != "passed"
            or material_kind != "finished"):
        raise DomainError("sales_finished_stock_required", "销售只允许使用成品仓的合格厂编成品")


def validate_sale_lines(lines, stocks, order_items, mappings, material_kinds):
    identities, totals, seen = {}, defaultdict(int), set()
    for line in lines:
        if line.order_item_id not in order_items:
            raise DomainError("sales_order_item_mismatch", "销售行不属于本订单")
        pair = line.order_item_id, line.stock_in_warehouse_id
        if pair in seen:
            raise DomainError("sales_line_duplicate", "相同订单明细和仓料请合并为一行")
        seen.add(pair)
        balance, stock = stocks[line.stock_in_warehouse_id]
        key = stock.product_code, stock.version, stock.edition
        _require_sale_stock(balance, stock, material_kinds[key].get(stock.item_code))
        item = order_items[line.order_item_id]
        if mappings.get(item.customer_product_code) != key[:2]:
            raise DomainError("sales_customer_product_mismatch", "成品的工程厂编和版本不匹配订单客编")
        if line.order_item_id in identities and identities[line.order_item_id] != key:
            raise DomainError("sales_item_edition_mixed", "同单同订单明细只能选择一个厂编、版本和版号")
        identities[line.order_item_id] = key
        totals[line.order_item_id] += line.quantity
    for item_id, quantity in totals.items():
        require_quantity(quantity)
        item = order_items[item_id]
        if item.delivered_quantity + quantity > item.quantity:
            raise DomainError("sales_order_exceeded", "累计销售数量超过客户订单数", status_code=409)
    return identities, dict(totals)


def create_sales_shipment(session, journal, actor, payload, order, items, mappings, material_kinds):
    require_sales_access(actor, "sales:add")
    if not payload.sender_name.strip():
        raise DomainError("sales_sender_required", "发货方名称不能为空")
    stocks = warehouse_stocks(session, [line.stock_in_warehouse_id for line in payload.lines])
    identities, totals = validate_sale_lines(payload.lines, stocks, items, mappings, material_kinds)
    number = f"S-{journal.no}"
    journal.record("sales_shipment", number)
    session.add(SalesShipment(no=number, **fact_values(journal, actor), order_no=order.order_no,
                              customer_code=order.customer_code, sender_name=payload.sender_name.strip()))
    session.flush()
    session.add_all([SalesShipmentItem(shipment_no=number, order_no=order.order_no, order_item_id=item_id,
                                      product_code=key[0], version=key[1], edition=key[2])
                     for item_id, key in sorted(identities.items())])
    session.flush()
    session.add_all([SalesShipmentLine(
        shipment_no=number, line_no=index, order_item_id=line.order_item_id,
        stock_in_warehouse_id=line.stock_in_warehouse_id, quantity=line.quantity,
        product_code=identities[line.order_item_id][0], version=identities[line.order_item_id][1],
        edition=identities[line.order_item_id][2],
    ) for index, line in enumerate(payload.lines, 1)])
    session.flush()
    return material_outcome("sales_shipment", number, sum(totals.values()), "pending")


def confirm_sales_shipment(session, journal, actor, number, payload, items, mappings, material_kinds, delivery_locks):
    head = found(session, SalesShipment, number)
    if head.confirmed_at is not None:
        raise DomainError("shipment_already_confirmed", "销售单已确认，不能重复扣料", status_code=409)
    lines = shipment_lines(session, number)
    chosen = {item.shipment_line_id: item for item in payload.lines}
    if len(chosen) != len(payload.lines):
        raise DomainError("shipment_source_duplicate", "销售明细不能重复")
    require_totals({line.id: line.quantity for line in lines},
                   {key: sum(source.quantity for source in item.sources) for key, item in chosen.items()})
    stocks = warehouse_stocks(session, [line.stock_in_warehouse_id for line in lines])
    _, totals = validate_sale_lines(lines, stocks, items, mappings, material_kinds)
    for code in sorted({balance.warehouse_code for balance, _ in stocks.values()}):
        require_warehouse_access(session, actor, code, p.WAREHOUSE_SALE_CONFIRM)
    groups = warehouse_source_groups(session, {
        line.id: (line.stock_in_warehouse_id, chosen[line.id].sources) for line in lines
    })
    movements = []
    for line in lines:
        movements.extend(MaterialLine(source.ref, -source.quantity, (SourceTake(source.source, source.quantity),))
                         for source in groups[line.id])
    journal.record("sales_shipment", number)
    journal.post(PostingBatch(materials=tuple(movements), deliveries=tuple(sorted(totals.items()))),
                 delivery_locks=delivery_locks)
    head.confirmed_by, head.confirmed_at, head.confirmed_ledger_no = actor.actor_id, journal.operated_at, journal.no
    return material_outcome("sales_shipment", number, sum(totals.values()), shipment_state(head))


def dispatch_sales_shipment(session, journal, actor, number, payload):
    head = found(session, SalesShipment, number)
    if payload.lines:
        raise DomainError("shipment_dispatch_sources_not_applicable", "登记实物发走不再次指定或扣用来源")
    if head.confirmed_at is None or head.dispatched_at is not None:
        raise DomainError("shipment_not_dispatchable", "销售单尚未确认或已登记发走", status_code=409)
    lines = shipment_lines(session, number)
    stocks = warehouse_stocks(session, [line.stock_in_warehouse_id for line in lines])
    for code in sorted({balance.warehouse_code for balance, _ in stocks.values()}):
        require_warehouse_access(session, actor, code, p.WAREHOUSE_SALE_CONFIRM)
    journal.record("sales_shipment", number)
    head.dispatched_by, head.dispatched_at, head.dispatched_ledger_no = actor.actor_id, journal.operated_at, journal.no
    return material_outcome("sales_shipment", number, sum(line.quantity for line in lines), shipment_state(head))
