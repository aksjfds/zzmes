"""Warehouse relocation keeps the original stock and progress dimensions."""

from sqlalchemy import case, func, select

from domain import permissions as p
from domain.material_moves import warehouse_purpose
from domain.material_posting import PostingBatch
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import Stock, StockInWarehouse, StockProgress, WarehouseBin
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_execution_materials import move_sources
from modules.planning.rebuilt_material_facts import fifo_groups, require_warehouse_accesses
from modules.planning.rebuilt_operation_access import require_department_operation
from modules.planning.rebuilt_stock_keys import WarehouseKey


def transfer_stock(session, journal, actor, payload):
    require_department_operation(actor, "warehouse", p.WAREHOUSE_TRANSFER)
    require_department_operation(actor, "warehouse", p.STOCK_VIEW)
    row = session.execute(select(StockInWarehouse, StockProgress.freeze_task_id).join(
        StockProgress, StockProgress.id == StockInWarehouse.progress_id,
    ).where(StockInWarehouse.id == payload.stock_in_warehouse_id)).first()
    if row is None:
        raise DomainError("warehouse_stock_missing", "所选库存不存在，请刷新", status_code=404)
    source, frozen_task = row
    origin, target = source.warehouse_code, payload.target_warehouse_code
    require_warehouse_accesses(session, actor, (origin, target), p.WAREHOUSE_TRANSFER)
    if origin == target:
        raise DomainError("same_warehouse", "请选择其他仓位")
    if frozen_task is not None:
        raise DomainError("frozen_stock", "冻结转仓物料须留在半成品仓")
    if source.quality_status == "scrap" or "scrap" in (warehouse_purpose(origin), warehouse_purpose(target)):
        raise DomainError("scrap_transfer", "报废仓和报废物料不能转仓")
    if warehouse_purpose(origin) != warehouse_purpose(target):
        raise DomainError("warehouse_purpose_mismatch", "成品仓和物料仓不能互转")
    if payload.quantity > source.quantity:
        raise DomainError("stock_insufficient", f"库存不足，当前可转 {source.quantity} 件", status_code=409)
    sources = fifo_groups(session, {source.id: (source.id, payload.quantity)})[source.id]
    key = WarehouseKey(source.stock_id, target, source.progress_id, source.quality_status)
    lines, _ = move_sources(sources, [key] * len(sources))
    journal.record("warehouse_transfer", journal.no)
    journal.post(PostingBatch(materials=lines))
    return {"data": {"record_kind": "warehouse_transfer", "record_no": journal.no,
                     "quantity": payload.quantity, "state": "confirmed"}}


def transfer_routes(session, numbers):
    # Multiple FIFO debits can feed one credit. Count only the credit.
    line, balance = OperationLedgerLine, StockInWarehouse
    return session.execute(select(
        line.ledger_no, Stock.item_code,
        func.max(case((line.quantity_delta < 0, WarehouseBin.name))).label("source_bin"),
        func.max(case((line.quantity_delta > 0, WarehouseBin.name))).label("target_bin"),
        func.sum(case((line.quantity_delta > 0, line.quantity_delta), else_=0)).label("quantity"),
    ).join_from(line, balance, balance.id == line.stock_in_warehouse_id).join(
        WarehouseBin, WarehouseBin.code == balance.warehouse_code,
    ).join(Stock, Stock.id == balance.stock_id).where(
        line.ledger_no.in_(numbers),
    ).group_by(line.ledger_no, Stock.item_code))
