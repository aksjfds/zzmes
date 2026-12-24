"""Sales orchestration: order L1, engineering L2, shipment L4, then posting."""

from modules.customer_orders.rebuilt_order_api import lock_open_order, lock_order_items, shipment_item_codes
from modules.engineering.rebuilt_planning_api import (
    read_published_designs,
)
from modules.errors import DomainError
from modules.planning import shipment_api as api
from modules.planning.accounting_api import DocumentKey
from modules.sales.rebuilt_customer_api import customer_names_by_codes
from schemas.rebuilt_materials import MaterialOperationEnvelope

from application.material_operation_locks import lock_material_subjects
from application.rebuilt_operations import execute_operation
from database import SessionLocal


def _designs(session, keys):
    return {key: design.material_kinds for key, design in read_published_designs(session, keys).items()}


def create_shipment(payload, *, request_id, actor):
    api.require_sales_access(actor, "sales:add")
    def perform(session, journal):
        order = lock_open_order(session, payload.order_no, purpose="shipment")
        items = lock_order_items(session, order.order_no, {line.order_item_id for line in payload.lines})
        keys = api.stock_edition_keys(session, [line.stock_in_warehouse_id for line in payload.lines])
        lock_material_subjects(session, (), products={key[0] for key in keys})
        return api.create_sales_shipment(session, journal, actor, payload, order, items,
                                         _designs(session, keys))
    return execute_operation(request_id, actor, "sales_shipment_create", payload, MaterialOperationEnvelope, perform)


def act_shipment(number, payload, *, request_id, actor):
    def perform(session, journal):
        before = api.discover_shipment(session, number)
        order = lock_open_order(session, before.order_no, purpose="shipment")
        items = lock_order_items(session, order.order_no, before.item_ids)
        locks = lock_material_subjects(
            session, (), products=before.product_codes, delivery_item_ids=before.item_ids,
            documents=[DocumentKey("sales_shipment", number)],
        )
        if api.discover_shipment(session, number) != before:
            raise DomainError("sales_shipment_changed", "销售关联已变化，请重试", status_code=409)
        api.require_visible_shipment(session, actor, number)
        keys = before.editions
        return api.confirm_sales_shipment(session, journal, actor, number, payload, items,
                                          _designs(session, keys), locks.deliveries)
    return execute_operation(request_id, actor, "sales_shipment_confirm", payload,
                             MaterialOperationEnvelope, perform, shipment_no=number)


def _read(perform):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return perform(session)


def _read_shipments(perform):
    def with_names(session):
        result = perform(session)
        data = result["data"]
        rows = data if isinstance(data, list) else [data]
        names = customer_names_by_codes(session, {row["customer_code"] for row in rows})
        for row in rows:
            row["customer_name"] = names[row["customer_code"]]
        return result
    return _read(with_names)


def list_shipments(actor, **filters):
    return _read_shipments(lambda session: api.list_sales_shipments(session, actor, **filters))


def finished_stock_options(actor, *, order_no=None, order_item_id=None, **filters):
    def read(session):
        for_order = order_no is not None or order_item_id is not None
        if for_order:
            api.require_sales_access(actor, "sales:add")
            if order_no is None or order_item_id is None:
                raise DomainError("shipment_item_required", "请选择订单明细")
            shipment_item_codes(session, order_no, order_item_id)
        elif actor.actor_role == "business":
            api.require_sales_access(actor, "sales:stock")
        return api.list_warehouse_stock(session, actor, finished=True, for_order=for_order, **filters)
    return _read(read)


def source_options(balance_id, *, actor, **filters):
    return _read(lambda session: api.warehouse_source_options(session, actor, balance_id, **filters))
