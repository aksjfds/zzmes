"""Warehouse movement, purchasing and shipment reports at their actual posting grain."""

from domain.permissions import require_report
from domain.time import BUSINESS_TIMEZONE
from sqlalchemy import Date, and_, case, cast, func, select, union_all

from modules.customer_orders.order_api import order_line_projection
from modules.engineering.node_api import operation_nodes
from modules.engineering.planning_api import material_labels_projection
from modules.planning.execution.persistence import Inspection, InspectionResult, OperationTask
from modules.planning.materials.persistence import (
    MaterialMove, MaterialMoveLine, MaterialRequestItem, SalesShipment, SalesShipmentLine, Stock,
    StockInOperation, StockInWarehouse, WarehouseBin,
)
from modules.planning.ledger.persistence import OperationLedger, OperationLedgerLine, OperationReversal
from modules.planning.handoffs.feed import move_received_quantity
from modules.planning.materials.queries import handoff_scope
from modules.planning.purchasing.purchase_facts import active_purchases
from modules.planning.reports.data import Column, ReportData, number
from modules.planning.shipments.queries import shipment_visibility
from modules.planning.warehouse.scope import allowed_bin
from modules.sales.customer_api import customer_names_projection


DAY = Column("day", "日期")
BIN = Column("warehouse", "仓位")
PRODUCT = Column("factory", "厂编", width=26)
MATERIAL = Column("material", "物料", width=24)


def _date(value):
    return cast(func.timezone(BUSINESS_TIMEZONE.key, value), Date).label("day")


def _warehouse(query, actor, code):
    return query.join(WarehouseBin, WarehouseBin.code == code).where(
        WarehouseBin.department_code == "warehouse", allowed_bin(actor, WarehouseBin.code),
    )


def _labels(query, source):
    labels = material_labels_projection()
    return query.outerjoin(labels, and_(
        labels.c.product_code == source.product_code, labels.c.finishing_code == source.finishing_code,
        labels.c.item_code == source.item_code,
    )).add_columns(
        func.concat_ws("\n", func.concat(source.product_code, "-", source.finishing_code, source.version),
                       labels.c.product_name).label("factory"),
        func.concat_ws(" · ", source.item_code, labels.c.item_name).label("material"),
    )


def _operation(session, code):
    names = {key: node["name"] for key, node in operation_nodes(session).items()}
    return case(names, value=code, else_=None) if names else code


def _warehouse_postings(actor):
    # Stock postings are immutable: omit both the original and the counter-entry of each reversal.
    line, ledger, position = OperationLedgerLine, OperationLedger, StockInWarehouse
    query = select(
        _date(ledger.operated_at), ledger.action_kind, ledger.no, line.id, position.stock_id,
        position.warehouse_code, WarehouseBin.name.label("warehouse"), line.quantity_delta,
    ).select_from(line).join(ledger, ledger.no == line.ledger_no).join(
        position, position.id == line.stock_in_warehouse_id,
    ).where(
        ledger.action_kind != "operation_reverse",
        ~select(OperationReversal.original_ledger_no).where(OperationReversal.original_ledger_no == ledger.no).exists(),
    )
    return _warehouse(query, actor, position.warehouse_code).subquery()


def _inventory(actor):
    posting = _warehouse_postings(actor).c
    transfer = posting.action_kind == "warehouse_transfer"
    delta = posting.quantity_delta

    def amount(condition, value):
        return func.sum(case((condition, value), else_=0))

    daily = select(
        posting.day, posting.warehouse_code, posting.warehouse, posting.stock_id, func.sum(delta).label("net"),
        amount(and_(~transfer, delta > 0), delta).label("incoming"),
        amount(and_(~transfer, delta < 0), -delta).label("outgoing"),
        amount(and_(transfer, delta > 0), delta).label("transfer_in"),
        amount(and_(transfer, delta < 0), -delta).label("transfer_out"),
    ).group_by(posting.day, posting.warehouse_code, posting.warehouse, posting.stock_id).subquery()
    # Calculate balances over all active days before applying the display date range.
    closing = func.sum(daily.c.net).over(
        partition_by=(daily.c.warehouse_code, daily.c.stock_id), order_by=daily.c.day,
    )
    totals = select(daily, closing.label("closing"), (closing - daily.c.net).label("opening")).subquery()
    query = _labels(select(totals).join(Stock, Stock.id == totals.c.stock_id), Stock)
    return ReportData("库存收发表", (
        DAY, BIN, PRODUCT, MATERIAL, number("opening", "期初"), number("incoming", "入库"),
        number("outgoing", "出库"), number("transfer_in", "转入"), number("transfer_out", "转出"), number("closing", "期末"),
    ), query, ("warehouse_code", "stock_id"))


def _inbound(session, actor):
    move, line = MaterialMove, MaterialMoveLine
    operation = func.coalesce(Inspection.qc_node_code, OperationTask.operation_node_code)
    # A receipt may include several lines of the same stock. Use each line's own receipt loss.
    receipts = select(
        _date(move.received_at), WarehouseBin.name.label("warehouse"), _operation(session, operation).label("source"),
        line.target_stock_id.label("stock_id"), move_received_quantity().label("incoming"),
        move.received_ledger_no.label("ledger_no"), line.id.label("line_id"),
    ).select_from(move).join(line, line.move_no == move.no).outerjoin(
        StockInOperation, StockInOperation.id == line.source_stock_in_operation_id,
    ).outerjoin(OperationTask, OperationTask.id == StockInOperation.task_id).outerjoin(
        InspectionResult, InspectionResult.no == line.inspection_result_no,
    ).outerjoin(Inspection, Inspection.no == InspectionResult.inspection_no).where(
        move.received_at.is_not(None), move.move_type.in_(("warehouse_in", "scrap_in")),
        handoff_scope(session, actor, side="receiver"),
    )
    receipts = _warehouse(receipts, actor, line.target_warehouse_code)
    posting = _warehouse_postings(actor).c
    direct = select(
        posting.day, posting.warehouse, case((posting.action_kind == "manual_stock", "登记入库"), else_="外购入库"),
        posting.stock_id, posting.quantity_delta, posting.no, posting.id,
    ).where(posting.action_kind.in_(("manual_stock", "purchase_receipt")), posting.quantity_delta > 0)
    facts = union_all(receipts, direct).subquery()
    query = select(facts).join(Stock, Stock.id == facts.c.stock_id).where(facts.c.incoming > 0)
    return ReportData("入库表", (DAY, BIN, Column("source", "来源"), PRODUCT, MATERIAL, number("incoming", "入库")),
                      _labels(query, Stock), ("ledger_no", "line_id"))


def _issues(session, actor):
    move, line = MaterialMove, MaterialMoveLine
    # Combine all FIFO lines of one request item before joining its original requested quantity.
    lines = select(
        _date(move.sent_at), line.request_item_id, line.stock_id, line.target_task_id, move.no,
        func.sum(line.quantity).label("issued"),
        func.sum(move_received_quantity()).label("received"),
    ).select_from(move).join(line, line.move_no == move.no).where(
        move.move_type == "requisition", move.sent_at.is_not(None), handoff_scope(session, actor, side="sender"),
    ).group_by(move.sent_at, line.request_item_id, line.stock_id, move.no, line.target_task_id).subquery()
    item = MaterialRequestItem
    query = select(
        lines, WarehouseBin.name.label("warehouse"), item.quantity.label("requested"),
        _operation(session, OperationTask.operation_node_code).label("operation"),
        (lines.c.issued - lines.c.received).label("lost"),
    ).select_from(lines).join(item, item.id == lines.c.request_item_id).join(
        StockInWarehouse, StockInWarehouse.id == item.stock_in_warehouse_id,
    ).join(OperationTask, OperationTask.id == lines.c.target_task_id).join(Stock, Stock.id == lines.c.stock_id)
    query = _warehouse(query, actor, StockInWarehouse.warehouse_code)
    return ReportData("发料表", (
        DAY, BIN, Column("operation", "领料工序"), PRODUCT, MATERIAL, number("requested", "申请数"),
        number("issued", "发料数"), number("received", "实收"), number("lost", "遗失"),
    ), _labels(query, Stock), ("no", "request_item_id", "stock_id"))


def _purchases(actor):
    facts = active_purchases()
    purchases = facts.c
    first = func.row_number().over(partition_by=purchases.purchase_no,
                                   order_by=(OperationLedger.operated_at, purchases.ledger_no))
    query = select(
        _date(OperationLedger.operated_at), purchases.ledger_no, purchases.purchase_no,
        case((first == 1, purchases.quantity), else_=0).label("ordered"),
        purchases.received, purchases.quantity_delta.label("accepted"), purchases.returned,
    ).select_from(facts).join(OperationLedger, OperationLedger.no == purchases.ledger_no).join(
        OperationTask, OperationTask.id == purchases.task_id,
    )
    query = _warehouse(query, actor, purchases.warehouse_code)
    return ReportData("外购入库表", (
        DAY, Column("purchase_no", "采购单号"), PRODUCT, MATERIAL, number("ordered", "采购数"),
        number("received", "接收"), number("accepted", "实收"), number("returned", "退货"),
    ), _labels(query, OperationTask), ("ledger_no",))


def _shipments(actor, department):
    line = SalesShipmentLine
    heads = select(SalesShipment.no, SalesShipment.confirmed_at, SalesShipment.customer_code, SalesShipment.order_no).where(
        SalesShipment.confirmed_at.is_not(None), shipment_visibility(actor),
    ).subquery()
    customer = customer_names_projection()
    query = select(
        heads.c.confirmed_at, heads.c.no, customer.c.name.label("customer"), heads.c.order_no,
        line.id, line.quantity,
    ).select_from(heads).join(line, line.shipment_no == heads.c.no).join(
        customer, customer.c.code == heads.c.customer_code,
    ).join(StockInWarehouse, StockInWarehouse.id == line.stock_in_warehouse_id).join(
        Stock, Stock.id == StockInWarehouse.stock_id,
    )
    if department == "warehouse":
        query = _warehouse(query, actor, StockInWarehouse.warehouse_code).add_columns(WarehouseBin.name.label("warehouse"))
        extra = BIN
    else:
        items = order_line_projection(select(heads.c.order_no))
        query = query.join(items, items.c.id == line.order_item_id).add_columns(items.c.customer_product_code)
        extra = Column("customer_product_code", "客编")
    return ReportData("销售出库表", (
        Column("confirmed_at", "出库时间"), Column("no", "出库单号"), Column("customer", "客户"),
        Column("order_no", "客户单号"), extra, PRODUCT, number("quantity", "已发货"),
    ), _labels(query, Stock), ("id",))


def warehouse_dataset(session, actor, department, filters, *, export=False):
    kind = filters.report_type
    require_report(actor, department, kind, export)
    if kind == "shipments":
        return _shipments(actor, department)
    if kind == "inventory":
        return _inventory(actor)
    if kind == "inbound":
        return _inbound(session, actor)
    if kind == "warehouse_issues":
        return _issues(session, actor)
    if kind == "purchases":
        return _purchases(actor)
    raise ValueError("Unknown warehouse report")
