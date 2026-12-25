"""Inbound results scoped by responsible workshop and available sources."""

from domain import permissions as p
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import aggregate_order_by

from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import (
    Inspection, InspectionResult, InspectionResultOutput, OperationTask, Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMoveLine, Stock, StockInOperation, StockSourceBalance,
)
from modules.planning.persistence_rebuilt_plans import StockingPlanItem
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_read_paging import read_list_page
from modules.planning.rebuilt_record_scope import assignment_visibility, inspection_visibility, result_visibility


def repair_scrap_credits(session, actor, balances):
    """Only credits from the permitted repair jobs, even if workshops share one balance."""
    source, balance = StockSourceBalance, StockInOperation
    return select(
        balance.id.label("balance_id"), source.source_ledger_line_id, source.remaining_quantity,
    ).select_from(source).join(balance, balance.id == source.stock_in_operation_id).join(
        OperationLedgerLine, OperationLedgerLine.id == source.source_ledger_line_id,
    ).join(Repair, Repair.created_ledger_no == OperationLedgerLine.ledger_no).where(
        balance.id.in_(balances), balance.department_code == "assembly", balance.task_id == Repair.task_id,
        balance.quality_status == "scrap", balance.work_status == "pending_scrap",
        balance.processing_worker_code.is_(None), balance.inspection_worker_code.is_(None),
        source.remaining_quantity > 0, assignment_visibility(session, actor, Repair),
    )


def repair_scrap_quantities(session, actor, balances):
    credits = repair_scrap_credits(session, actor, balances).subquery().c
    return session.execute(select(credits.balance_id, func.sum(credits.remaining_quantity)).group_by(credits.balance_id))


def direct_scrap_results(session, actor, *, balances=None, numbers=None):
    output, source, balance = InspectionResultOutput, StockSourceBalance, StockInOperation
    result = InspectionResult
    remaining = func.sum(source.remaining_quantity)
    claimed = select(MaterialMoveLine.id).where(
        MaterialMoveLine.inspection_result_no == result.no, MaterialMoveLine.result_type == "scrap",
    ).exists()
    query = select(balance.id.label("balance_id"), result.no.label("result_no"), remaining.label("quantity")).select_from(
        output,
    ).join(result, result.no == output.inspection_result_no).join(
        source, source.source_ledger_line_id == output.ledger_line_id,
    ).join(balance, balance.id == source.stock_in_operation_id).where(
        result.inspection_no.is_(None), result_visibility(session, actor), output.result_type == "scrap", ~claimed,
        balance.department_code == actor.department_code, balance.quality_status == "scrap",
        balance.work_status == "pending_scrap", balance.stock_id == result.stock_id,
    ).group_by(balance.id, result.no, result.scrap_quantity).having(remaining == result.scrap_quantity, remaining > 0)
    if balances is not None:
        query = query.where(balance.id.in_(balances))
    if numbers is not None:
        query = query.where(result.no.in_(numbers))
    return session.execute(query.order_by(result.no))


def _available_results(session, actor, kinds):
    output, source, balance = InspectionResultOutput, StockSourceBalance, StockInOperation
    result, ticket = InspectionResult, Inspection
    passed = output.result_type == "passed"
    expected = case((passed, result.passed_quantity), else_=result.scrap_quantity)
    remaining = func.sum(source.remaining_quantity)
    claimed = select(MaterialMoveLine.id).where(
        MaterialMoveLine.inspection_result_no == result.no,
        MaterialMoveLine.result_type == output.result_type,
    ).exists()
    return select(
        func.min(output.id).label("id"), result.no.label("result_no"), result.stock_id,
        output.result_type, ticket.task_id, ticket.qc_task_id, remaining.label("quantity"),
        ticket.no.label("inspection_no"), ticket.qc_node_code, ticket.inspection_type,
        func.array_agg(aggregate_order_by(balance.progress_id.distinct(), balance.progress_id)).label("progress_ids"),
    ).select_from(output).join(result, result.no == output.inspection_result_no).join(
        ticket, ticket.no == result.inspection_no,
    ).join(source, source.source_ledger_line_id == output.ledger_line_id).join(
        balance, balance.id == source.stock_in_operation_id,
    ).where(
        inspection_visibility(session, actor), output.result_type.in_(kinds), ~claimed,
        balance.department_code == "qc", balance.task_id == ticket.qc_task_id,
        balance.stock_id == result.stock_id, balance.quality_status == output.result_type,
        or_(and_(passed, ticket.inspection_type.in_(("main", "freeze")), balance.work_status == "idle"),
            and_(output.result_type == "scrap", balance.work_status == "pending_scrap")),
    ).group_by(
        result.no, result.stock_id, result.passed_quantity, result.scrap_quantity,
        output.result_type, ticket.task_id, ticket.qc_task_id, ticket.no, ticket.qc_node_code, ticket.inspection_type,
    ).having(remaining == expected, remaining > 0)


def _inbound_groups(source, *, preview=False):
    results = source.c
    tasks = task_plan_statement(
        OperationTask.id, OperationTask.node_code, StockingPlanItem.entry_point_code,
    ).subquery()
    # 报废只进报废仓。合格料保留实际路线节点和备料指定入库点，避免混开。
    passed = results.result_type == "passed"
    details = []
    if preview:
        line = func.json_build_object(
            "plan_no", tasks.c.plan_no, "inspection_no", results.inspection_no,
            "qc_node_code", results.qc_node_code, "quantity", results.quantity,
        )
        details.append(func.json_agg(aggregate_order_by(line, results.result_no)).label("sources"))
    return select(
        *details, func.min(results.id).label("id"), results.stock_id, results.result_type,
        func.sum(results.quantity).label("quantity"),
        func.array_agg(tasks.c.plan_no.distinct()).filter(tasks.c.frozen).label("frozen_plan_nos"),
        func.array_agg(aggregate_order_by(results.result_no, results.result_no)).label("result_nos"),
        func.array_agg(aggregate_order_by(tasks.c.plan_no.distinct(), tasks.c.plan_no)).label("plan_nos"),
    ).select_from(tasks).join(source, results.task_id == tasks.c.id).join(
        OperationTask, OperationTask.id == results.qc_task_id,
    ).group_by(
        results.stock_id, results.result_type, results.progress_ids,
        case((passed, tasks.c.node_code)), case((passed, OperationTask.node_code)),
        case((passed, tasks.c.entry_point_code)),
        case((results.inspection_type == "freeze", results.task_id)),
    )


def list_quality_materials(session, actor, *, page_number=None, cursor=None, limit=50):
    if actor.actor_role != "production" or actor.department_code != "qc":
        raise DomainError("quality_material_denied", "仅品质部可查看待入库物料", status_code=403)
    p.require_grant(actor.permissions, p.MATERIAL_VIEW, p.QC_IN, p.QC_SCRAP)
    kinds = [kind for kind, grant in (("passed", p.QC_IN), ("scrap", p.QC_SCRAP))
             if grant in actor.permissions or p.MATERIAL_VIEW in actor.permissions]
    results = _available_results(session, actor, kinds).subquery()
    groups = _inbound_groups(results, preview=True).subquery()
    labels = material_labels_projection()
    query = select(
        groups.c.id, groups.c.sources, groups.c.result_type, groups.c.result_nos, groups.c.plan_nos, groups.c.frozen_plan_nos, groups.c.quantity,
        Stock.product_code, Stock.version, Stock.edition, Stock.item_code, labels.c.item_name, labels.c.product_name,
    ).select_from(groups).join(Stock, Stock.id == groups.c.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version,
        labels.c.item_code == Stock.item_code,
    ))
    rows, following, total = read_list_page(session, query, ("id",), page_number=page_number, cursor=cursor, limit=limit)
    return {"data": rows, "total": total, "next_cursor": following}


def require_inbound_group(session, actor, kind, numbers):
    if actor.actor_role == "production" and actor.department_code != "qc" and kind == "scrap":
        p.require_grant(actor.permissions, p.SCRAP_IN)
        rows = direct_scrap_results(session, actor, numbers=numbers).all()
        if len(rows) != len(numbers) or len({row.balance_id for row in rows}) != 1:
            raise DomainError("inbound_group_changed", "报废物料已变化或不可合并，请刷新后重试", status_code=409)
        return
    if actor.actor_role != "production" or actor.department_code != "qc":
        raise DomainError("quality_material_denied", "仅品质部可合并入库", status_code=403)
    p.require_grant(actor.permissions, p.QC_IN if kind == "passed" else p.QC_SCRAP)
    results = _available_results(session, actor, (kind,)).where(InspectionResult.no.in_(numbers)).subquery()
    group = _inbound_groups(results).having(func.count() == len(numbers))
    if session.execute(group).first() is None:
        raise DomainError("inbound_group_changed", "物料已变化或不可合并，请刷新后重试", status_code=409)
