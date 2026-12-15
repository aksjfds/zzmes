"""Only obligations supported by the new commands, scoped before cursor paging."""

from domain import permissions as p
from sqlalchemy import (
    BigInteger,
    Text,
    and_,
    case,
    cast,
    func,
    literal,
    or_,
    select,
    union_all,
)
from sqlalchemy.orm import aliased

from modules.customer_orders.rebuilt_order_api import order_dates_projection
from modules.engineering.rebuilt_planning_api import route_edge_references
from modules.errors import DomainError
from modules.identity.read_api import require_bound_inspector
from modules.planning.persistence_rebuilt_execution import (
    Inspection,
    OperationTask,
    Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialHandoff,
    MaterialHandoffLine,
    MaterialRequest,
    MaterialRequestItem,
    SalesShipment,
    SalesShipmentLine,
    StockInOperation,
    StockProgressOperation,
    StockSourceBalance,
    WarehouseBin,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_progress_facts import dispatch_facts
from modules.planning.rebuilt_read_paging import read_page
from modules.planning.rebuilt_record_scope import handoff_visibility, record_visibility
from modules.planning.rebuilt_shipment_queries import shipment_visibility


def _row(action, kind, number, quantity, occurred_at, task_id=None):
    return select(
        cast(action, Text).label("action"), literal(kind, Text).label("record_kind"),
        cast(number, Text).label("record_no"), quantity.label("quantity"), occurred_at.label("occurred_at"),
        cast(task_id, BigInteger).label("task_id"),
    )


def _handoffs(session, actor, tasks):
    head, line = MaterialHandoff, MaterialHandoffLine
    quantity = select(func.sum(line.quantity)).where(line.handoff_no == head.no).correlate(head).scalar_subquery()
    queries = []
    existing_issue = select(line.id).join(tasks, tasks.c.id == line.target_task_id).where(
        line.handoff_no == head.no, or_(tasks.c.status == "completed", and_(tasks.c.status == "published", ~tasks.c.frozen)),
    ).exists()
    if p.HANDOFF_CONFIRM in actor.permissions:
        queries.append(_row("issue_handoff", "material_handoff", head.no, quantity, head.created_at).where(
            head.transfer_mode == "transit", head.confirmed_at.is_(None), head.received_at.is_(None),
            handoff_visibility(session, actor, side="sender"),
            or_(head.handoff_type.in_(("warehouse_in", "scrap_in")), existing_issue),
        ))
    if p.HANDOFF_RECEIVE in actor.permissions:
        queries.append(_row("receive_handoff", "material_handoff", head.no, quantity, head.confirmed_at).where(
            head.transfer_mode == "transit", head.confirmed_at.is_not(None), head.received_at.is_(None),
            handoff_visibility(session, actor, side="receiver"),
        ))
    if p.QC_RECEIVE in actor.permissions:
        queries.append(_row("receive_inspection", "inspection", Inspection.no, quantity, head.created_at,
                            Inspection.qc_task_id).select_from(head).join(
            Inspection, Inspection.handoff_no == head.no,
        ).where(head.handoff_type == "inspection", head.received_at.is_(None),
                handoff_visibility(session, actor, side="receiver")))
    kinds = [kind for kind, grant in (("passed_transfer", p.TRANSFER_CONFIRM), ("repair_transfer", p.REPAIR_RECEIVE))
             if grant in actor.permissions]
    if kinds:
        queries.append(_row("receive_result_transfer", "material_handoff", head.no, quantity, head.created_at).where(
            head.handoff_type.in_(kinds), head.received_at.is_(None), handoff_visibility(session, actor, side="receiver"),
        ))
    return queries


def _requests(session, actor, tasks):
    if p.REQUEST_TICKET not in actor.permissions:
        return []
    request = MaterialRequest
    quantity = select(func.sum(MaterialRequestItem.quantity)).where(
        MaterialRequestItem.request_no == request.no,
    ).correlate(request).scalar_subquery()
    return [_row("open_requisition", "material_request", request.no, quantity, request.created_at,
                 request.target_task_id).join(tasks, tasks.c.id == request.target_task_id).join(
        WarehouseBin, WarehouseBin.code == request.warehouse_code,
    ).where(
        WarehouseBin.department_code == actor.department_code, tasks.c.status == "published", ~tasks.c.frozen,
        ~select(MaterialHandoff.no).where(MaterialHandoff.request_no == request.no).exists(),
    )]


def _completed_material(facts, actor):
    target, completed = aliased(OperationTask), aliased(StockProgressOperation)
    edges = route_edge_references()
    destination = select(target.id).join(edges, and_(edges.c.route_id == target.route_id,
                                                   edges.c.target_node_code == target.node_code)).where(
        target.plan_type == OperationTask.plan_type, target.plan_id == OperationTask.plan_id,
        target.department_code == OperationTask.department_code, target.route_id == OperationTask.route_id,
        edges.c.source_node_code == OperationTask.node_code,
        ~select(completed.progress_id).where(completed.progress_id == StockInOperation.progress_id,
                                             completed.node_code == target.node_code).correlate(target, StockInOperation).exists(),
    ).correlate(OperationTask, StockInOperation).exists()
    receipt = select(MaterialHandoff.received_ledger_no).join(
        MaterialHandoffLine, MaterialHandoffLine.handoff_no == MaterialHandoff.no,
    ).where(MaterialHandoff.handoff_type == "passed_transfer", MaterialHandoff.received_at.is_not(None),
            MaterialHandoffLine.inspection_result_no == facts.c.inspection_result_no).correlate(facts)
    return select(StockSourceBalance.source_ledger_line_id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).join(StockInOperation, StockInOperation.id == StockSourceBalance.stock_in_operation_id).join(
        OperationTask, OperationTask.id == StockInOperation.task_id,
    ).join(StockProgressOperation, and_(StockProgressOperation.progress_id == StockInOperation.progress_id,
                                      StockProgressOperation.node_code == OperationTask.node_code)).where(
        StockInOperation.task_id == facts.c.task_id, StockInOperation.department_code == actor.department_code,
        StockInOperation.quality_status == "passed", StockInOperation.work_status == "idle",
        StockSourceBalance.remaining_quantity > StockSourceBalance.reserved_quantity,
        destination,
        or_(and_(facts.c.inspection_no.is_(None), OperationLedgerLine.ledger_no == facts.c.result_ledger_no),
            OperationLedgerLine.ledger_no.in_(receipt)),
    ).correlate(facts).exists()


def _execution(session, actor, tasks):
    facts = dispatch_facts()
    queries = []
    submit = or_(and_(facts.c.record_kind == "assignment", p.GRIND_ISSUE in actor.permissions),
                 and_(facts.c.record_kind == "repair", p.REPAIR_RETURN in actor.permissions))
    if actor.position != "worker":
        query = select(
            case((facts.c.record_kind == "repair", "submit_repair"), else_="submit_assignment").label("action"),
            facts.c.record_kind, facts.c.record_no, facts.c.quantity, facts.c.created_at.label("occurred_at"),
            facts.c.task_id,
        ).where(facts.c.processing_record_no.is_(None), submit,
                record_visibility(session, actor, facts.c.record_kind, facts.c.record_no))
        queries.append(query)
    if actor.department_code == "qc" and actor.position != "worker" and p.QC_ASSIGN in actor.permissions:
        queries.append(_row("assign_inspection", "inspection", facts.c.inspection_no, facts.c.quantity,
                            facts.c.inspection_received_at, facts.c.qc_task_id).where(
            facts.c.inspection_received_at.is_not(None), facts.c.quality_assignment_no.is_(None),
            record_visibility(session, actor, literal("inspection"), facts.c.inspection_no),
        ))
    if actor.position == "worker":
        allowed = or_(and_(facts.c.record_kind == "assignment", p.QC_INSPECT in actor.permissions),
                      and_(facts.c.record_kind == "repair", p.QC_REINSPECT in actor.permissions))
        queries.append(_row("record_inspection_result", "quality_assignment", facts.c.quality_assignment_no,
                            facts.c.quantity, facts.c.quality_assigned_at, facts.c.qc_task_id).where(
            facts.c.quality_assignment_no.is_not(None), facts.c.inspection_result_no.is_(None),
            facts.c.inspector_worker_code == actor.worker_code, allowed,
        ))
    else:
        for kind, action, grant in (
            ("passed", "open_passed_handoff", p.QC_GOOD),
            ("repair", "open_repair_transfer", p.QC_REPAIR_ORIGINAL),
            ("scrap", "open_scrap_handoff", p.QC_SCRAP),
        ):
            if actor.department_code == "qc":
                if grant not in actor.permissions:
                    continue
            elif kind != "scrap" or p.HANDOFF_CREATE not in actor.permissions:
                continue
            amount = getattr(facts.c, f"{kind}_quantity")
            claimed = select(MaterialHandoffLine.id).where(
                MaterialHandoffLine.inspection_result_no == facts.c.inspection_result_no,
                MaterialHandoffLine.result_type == kind,
            ).exists()
            queries.append(_row(action, "inspection_result", facts.c.inspection_result_no, amount,
                                facts.c.result_at, func.coalesce(facts.c.qc_task_id, facts.c.task_id)).where(
                facts.c.inspection_result_no.is_not(None), amount > 0, ~claimed,
                record_visibility(session, actor, literal("inspection_result"), facts.c.inspection_result_no),
            ))
        if p.GRIND_ASSIGN in actor.permissions:
            returned = select(MaterialHandoff.no).join(
                MaterialHandoffLine, MaterialHandoffLine.handoff_no == MaterialHandoff.no,
            ).where(MaterialHandoffLine.inspection_result_no == facts.c.inspection_result_no,
                    MaterialHandoff.handoff_type == "repair_transfer", MaterialHandoff.received_at.is_not(None)).exists()
            queries.append(_row("create_repair", "inspection_result", facts.c.inspection_result_no,
                                facts.c.repair_quantity, facts.c.result_at, facts.c.task_id).where(
                facts.c.repair_quantity > 0, or_(facts.c.inspection_no.is_(None), returned),
                ~select(Repair.no).where(Repair.source_inspection_result_no == facts.c.inspection_result_no).exists(),
                record_visibility(session, actor, literal("assignment"), facts.c.assignment_no),
            ))
        if actor.department_code != "qc" and p.HANDOFF_CREATE in actor.permissions:
            queries.append(_row("review_operation_transfer", "inspection_result", facts.c.inspection_result_no,
                                facts.c.passed_quantity, facts.c.result_at, facts.c.task_id).join(
                tasks, tasks.c.id == facts.c.task_id,
            ).where(facts.c.passed_quantity > 0, tasks.c.status == "published", ~tasks.c.frozen,
                    _completed_material(facts, actor),
                    record_visibility(session, actor, literal("assignment"), facts.c.assignment_no)))
    return queries


def _sales(actor):
    if p.WAREHOUSE_SALE_CONFIRM not in actor.permissions:
        return []
    sale = SalesShipment
    orders = order_dates_projection()
    quantity = select(func.sum(SalesShipmentLine.quantity)).where(
        SalesShipmentLine.shipment_no == sale.no,
    ).correlate(sale).scalar_subquery()
    query = _row(case((sale.confirmed_at.is_(None), "confirm_sale"), else_="dispatch_sale"),
                 "sales_shipment", sale.no, quantity, sale.created_at).join(orders, orders.c.order_no == sale.order_no).where(
        shipment_visibility(actor), sale.dispatched_at.is_(None),
        or_(sale.confirmed_at.is_not(None), orders.c.closed_at.is_(None)),
    )
    return [query]


def list_workbench_todos(session, actor, *, cursor=None, limit=50, record_kind=None):
    p.require_grant(actor.permissions, p.TODO_VIEW, p.QC_INSPECT, p.QC_REINSPECT)
    if actor.actor_role != "production" or not actor.department_code:
        raise DomainError("todo_department_required", "请使用负责部门账户查看待办", status_code=403)
    if actor.position == "worker":
        require_bound_inspector(session, actor.actor_id, actor.worker_code)
    tasks = task_plan_statement(*OperationTask.__table__.c).subquery()
    queries = _execution(session, actor, tasks)
    if actor.position != "worker":
        queries += _handoffs(session, actor, tasks) + _requests(session, actor, tasks) + _sales(actor)
    if not queries:
        return {"data": [], "next_cursor": None}
    facts = union_all(*queries).subquery()
    query = select(facts).where(facts.c.quantity > 0)
    if record_kind is not None:
        query = query.where(facts.c.record_kind == record_kind)
    rows, following = read_page(session, query, ("occurred_at", "record_kind", "record_no", "action"),
                                 cursor=cursor, limit=limit)
    return {"data": rows, "next_cursor": following}
