"""Pending QC inbound lots, grouped only after workshop and source checks."""

from domain import permissions as p
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import aggregate_order_by

from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import (
    Inspection, InspectionResult, InspectionResultOutput, OperationTask,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMoveLine, Stock, StockInOperation, StockSourceBalance,
)
from modules.planning.persistence_rebuilt_plans import StockingPlanItem
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_read_paging import read_list_page
from modules.planning.rebuilt_record_scope import inspection_visibility


def _available_results(session, actor, kinds):
    output, source, balance = InspectionResultOutput, StockSourceBalance, StockInOperation
    result, ticket = InspectionResult, Inspection
    passed = output.result_type == "passed"
    expected = case((passed, result.passed_quantity), else_=result.scrap_quantity)
    remaining = func.sum(source.remaining_quantity - source.reserved_quantity)
    claimed = select(MaterialMoveLine.id).where(
        MaterialMoveLine.inspection_result_no == result.no,
        MaterialMoveLine.result_type == output.result_type,
    ).exists()
    return select(
        func.min(output.id).label("id"), result.no.label("result_no"), result.stock_id,
        output.result_type, ticket.task_id, ticket.qc_task_id, remaining.label("quantity"),
        func.array_agg(aggregate_order_by(balance.progress_id.distinct(), balance.progress_id)).label("progress_ids"),
    ).select_from(output).join(result, result.no == output.inspection_result_no).join(
        ticket, ticket.no == result.inspection_no,
    ).join(source, source.source_ledger_line_id == output.ledger_line_id).join(
        balance, balance.id == source.stock_in_operation_id,
    ).where(
        inspection_visibility(session, actor), output.result_type.in_(kinds), ~claimed,
        balance.department_code == "qc", balance.task_id == ticket.qc_task_id,
        balance.stock_id == result.stock_id, balance.quality_status == output.result_type,
        or_(and_(passed, ticket.inspection_type == "main", balance.work_status == "idle"),
            and_(output.result_type == "scrap", balance.work_status == "pending_scrap")),
    ).group_by(
        result.no, result.stock_id, result.passed_quantity, result.scrap_quantity,
        output.result_type, ticket.task_id, ticket.qc_task_id,
    ).having(remaining == expected, remaining > 0)


def _inbound_groups(source):
    results = source.c
    tasks = task_plan_statement(
        OperationTask.id, OperationTask.node_code, StockingPlanItem.entry_point_code,
    ).subquery()
    # 报废只进报废仓。合格料保留实际路线节点和备料指定入库点，避免混开。
    passed = results.result_type == "passed"
    return select(
        func.min(results.id).label("id"), results.stock_id, results.result_type,
        func.sum(results.quantity).label("quantity"),
        func.array_agg(aggregate_order_by(results.result_no, results.result_no)).label("result_nos"),
        func.array_agg(aggregate_order_by(tasks.c.plan_no.distinct(), tasks.c.plan_no)).label("plan_nos"),
    ).select_from(tasks).join(source, results.task_id == tasks.c.id).join(
        OperationTask, OperationTask.id == results.qc_task_id,
    ).group_by(
        results.stock_id, results.result_type, results.progress_ids,
        case((passed, tasks.c.node_code)), case((passed, OperationTask.node_code)),
        case((passed, tasks.c.entry_point_code)),
    )


def list_quality_materials(session, actor, *, page_number=None, cursor=None, limit=50):
    if actor.actor_role != "production" or actor.department_code != "qc":
        raise DomainError("quality_material_denied", "仅品质部可查看待入库物料", status_code=403)
    p.require_grant(actor.permissions, p.MATERIAL_VIEW, p.QC_GOOD, p.QC_SCRAP)
    kinds = [kind for kind, grant in (("passed", p.QC_GOOD), ("scrap", p.QC_SCRAP))
             if grant in actor.permissions or p.MATERIAL_VIEW in actor.permissions]
    results = _available_results(session, actor, kinds).subquery()
    groups = _inbound_groups(results).subquery()
    labels = material_labels_projection()
    query = select(
        groups.c.id, groups.c.result_type, groups.c.result_nos, groups.c.plan_nos, groups.c.quantity,
        Stock.product_code, Stock.version, Stock.edition, Stock.item_code, labels.c.item_name,
    ).select_from(groups).join(Stock, Stock.id == groups.c.stock_id).join(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version,
        labels.c.item_code == Stock.item_code,
    ))
    rows, following, total = read_list_page(session, query, ("id",), page_number=page_number, cursor=cursor, limit=limit)
    return {"data": rows, "total": total, "next_cursor": following}


def require_inbound_group(session, actor, kind, numbers):
    if actor.actor_role != "production" or actor.department_code != "qc":
        raise DomainError("quality_material_denied", "仅品质部可合并入库", status_code=403)
    p.require_grant(actor.permissions, p.QC_GOOD if kind == "passed" else p.QC_SCRAP)
    results = _available_results(session, actor, (kind,)).where(InspectionResult.no.in_(numbers)).subquery()
    group = _inbound_groups(results).having(func.count() == len(numbers))
    if session.execute(group).first() is None:
        raise DomainError("inbound_group_changed", "物料已变化或不可合并，请刷新后重试", status_code=409)
