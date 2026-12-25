"""Replacement parts for assembly repairs, allocated from existing task stock."""

from collections import defaultdict

from sqlalchemy import func, select

from modules.engineering.rebuilt_planning_api import assembly_components
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import RepairItem
from modules.planning.persistence_rebuilt_inventory import (
    Stock, StockInOperation, StockProgressOperation, StockProgressProcess, StockSourceBalance,
)
from modules.planning.rebuilt_execution_facts import HeldSource


def _available(task, codes):
    row = StockInOperation
    return (
        row.department_code == task.department_code, row.task_id == task.id, row.quantity > 0,
        row.work_status == "idle", row.quality_status.in_(("passed", "unclassified")),
        row.processing_worker_code.is_(None), row.inspection_worker_code.is_(None),
        Stock.product_code == task.product_code, Stock.version == task.version, Stock.edition == task.edition,
        Stock.item_code.in_(tuple(codes)), Stock.item_code != task.item_code,
        ~select(StockProgressProcess.progress_id).where(StockProgressProcess.progress_id == row.progress_id).exists(),
        ~select(StockProgressOperation.progress_id).where(
            StockProgressOperation.progress_id == row.progress_id, StockProgressOperation.node_code == task.node_code,
        ).exists(),
    )


def replacement_options(session, task):
    if task.operation_node_code != "OP-ASSEMBLY":
        return []
    key = task.product_code, task.version, task.item_code
    parts = {code: (name, usage) for code, name, usage in assembly_components(session, [key])[key]}
    if not parts:
        return []
    row = StockInOperation
    query = select(Stock.id, Stock.item_code, func.sum(row.quantity)).select_from(row).join(
        Stock, Stock.id == row.stock_id,
    ).where(*_available(task, parts)).group_by(Stock.id, Stock.item_code).order_by(Stock.item_code)
    return [dict(stock_id=identity, item_code=code, item_name=parts[code][0], unit_usage=parts[code][1],
                 available_quantity=int(quantity)) for identity, code, quantity in session.execute(query)]


def replacement_sources(session, task, config, payload):
    if not payload.extra_items:
        return ()
    usages = {part.item_code: part.usage_quantity for part in config.components}
    if task.operation_node_code != "OP-ASSEMBLY" or not usages:
        raise DomainError("repair_replacement_denied", "只有装配返修可以更换配件")
    needs = {item.stock_id: item.quantity for item in payload.extra_items}
    if len(needs) != len(payload.extra_items):
        raise DomainError("duplicate_replacement", "同一配件请合并填写")
    credit, row = StockSourceBalance, StockInOperation
    query = select(credit, row, Stock.item_code).select_from(credit).join(
        row, row.id == credit.stock_in_operation_id,
    ).join(Stock, Stock.id == row.stock_id).where(
        *_available(task, usages), row.stock_id.in_(tuple(needs)), credit.remaining_quantity > 0,
    ).order_by(credit.source_ledger_line_id)
    sources = []
    with session.execute(query.execution_options(yield_per=256)) as rows:
        for source, balance, code in rows:
            identity = balance.stock_id
            if identity not in needs:
                continue
            limit = payload.quantity * usages[code]
            if needs[identity] > limit:
                raise DomainError("replacement_limit", f"{code} 最多可更换 {limit} 件")
            take = min(needs[identity], source.remaining_quantity)
            sources.append(HeldSource(source.source_ledger_line_id, take, balance))
            needs[identity] -= take
            if not needs[identity]:
                del needs[identity]
                if not needs:
                    break
    if needs:
        raise DomainError("replacement_unavailable", "所选配件不在本次装配清单内或可用数量不足，请刷新后重试", status_code=409)
    return tuple(sources)


def record_replacements(session, number, sources):
    totals = defaultdict(int)
    for source in sources:
        totals[source.balance.id, source.balance.stock_id] += source.quantity
    session.add_all([RepairItem(repair_no=number, line_no=index, stock_id=stock_id,
                                source_stock_in_operation_id=balance_id, quantity=quantity)
                     for index, ((balance_id, stock_id), quantity) in enumerate(totals.items(), 1)])
