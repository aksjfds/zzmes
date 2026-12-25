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
from modules.engineering.rebuilt_planning_api import process_set_members_projection, route_edge_references
from modules.errors import DomainError
from modules.planning.rebuilt_document_feed import returned_quantity
from modules.planning.rebuilt_read_paging import read_list_page
from modules.planning.persistence_rebuilt_execution import (
    Inspection,
    InspectionResult,
    OperationTask,
    Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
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
from modules.planning.rebuilt_record_scope import handoff_visibility, inspection_visibility, record_visibility
from modules.planning.rebuilt_warehouse_scope import allowed_bin
from modules.planning.rebuilt_shipment_queries import shipment_visibility


def _row(action, kind, number, quantity, occurred_at, task_id=None):
    return select(
        cast(action, Text).label("action"), literal(kind, Text).label("record_kind"),
        cast(number, Text).label("record_no"), quantity.label("quantity"), occurred_at.label("occurred_at"),
        cast(task_id, BigInteger).label("task_id"),
    )


def _handoffs(session, actor, tasks):
    head, line = MaterialMove, MaterialMoveLine
    quantity = select(func.sum(line.quantity)).where(line.move_no == head.no).correlate(head).scalar_subquery()
    queries = []
    receipts = [kind for kind, grant in p.ORDINARY_RECEIVE.items() if grant in actor.permissions]
    if receipts:
        queries.append(_row("receive_handoff", "material_move", head.no, quantity, head.sent_at).where(
            head.move_type.in_(receipts),
            head.sent_at.is_not(None), head.received_at.is_(None),
            handoff_visibility(session, actor, side="receiver"),
        ))
    if p.QC_RECEIVE in actor.permissions:
        queries.append(_row("receive_inspection", "inspection", Inspection.no, Inspection.quantity,
                            Inspection.sent_at, Inspection.qc_task_id).where(
            Inspection.received_at.is_(None), inspection_visibility(session, actor)))
    if p.RETURN_RECEIVE in actor.permissions:
        queries.append(_row("receive_result_transfer", "material_move", head.no, quantity, head.sent_at).where(
            head.move_type == "return_transfer", head.sent_at.is_not(None), head.received_at.is_(None),
            handoff_visibility(session, actor, side="receiver"),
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
        allowed_bin(actor, WarehouseBin.code),
        ~select(MaterialMove.no).where(MaterialMove.request_no == request.no).exists(),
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
    receipt = select(MaterialMove.received_ledger_no).join(
        MaterialMoveLine, MaterialMoveLine.move_no == MaterialMove.no,
    ).where(MaterialMove.move_type == "return_transfer", MaterialMoveLine.result_type == "passed", MaterialMove.received_at.is_not(None),
            MaterialMoveLine.inspection_result_no == facts.c.inspection_result_no).correlate(facts)
    return select(StockSourceBalance.source_ledger_line_id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).join(StockInOperation, StockInOperation.id == StockSourceBalance.stock_in_operation_id).join(
        OperationTask, OperationTask.id == StockInOperation.task_id,
    ).join(StockProgressOperation, and_(StockProgressOperation.progress_id == StockInOperation.progress_id,
                                      StockProgressOperation.node_code == OperationTask.node_code)).where(
        StockInOperation.task_id == facts.c.task_id, StockInOperation.department_code == actor.department_code,
        StockInOperation.quality_status == "passed", StockInOperation.work_status == "idle",
        StockSourceBalance.remaining_quantity > 0,
        destination,
        or_(and_(facts.c.inspection_no.is_(None), OperationLedgerLine.ledger_no == facts.c.result_ledger_no),
            OperationLedgerLine.ledger_no.in_(receipt)),
    ).correlate(facts).exists()


def _execution(session, actor, tasks):
    facts = dispatch_facts()
    steps = process_set_members_projection()
    unrouted = OperationTask.process_set_id.is_(None)
    self_check = steps.c.inspection_after == "self"
    process_check = steps.c.inspection_after != "self"
    main_check = and_(steps.c.process_set_id.is_not(None), steps.c.inspection_after.is_(None))
    queries = []
    direct = select(Repair.no).join(
        InspectionResult, InspectionResult.no == Repair.source_inspection_result_no,
    ).where(Repair.no == facts.c.record_no, InspectionResult.inspection_no.is_(None)).exists()
    submit = or_(
        and_(facts.c.record_kind == "assignment", or_(
            and_(or_(unrouted, self_check), p.GRIND_RESULT in actor.permissions),
            and_(or_(unrouted, process_check), p.GRIND_ISSUE in actor.permissions),
            and_(main_check, p.MAIN_INSPECTION in actor.permissions),
        )),
        and_(facts.c.record_kind == "repair", or_(
            and_(facts.c.assignment_no.is_not(None), or_(unrouted, direct), p.REPAIR_RESULT in actor.permissions),
            and_(~direct, p.REPAIR_RETURN in actor.permissions),
        )),
    )
    query = select(
        case((facts.c.record_kind == "repair", "submit_repair"), else_="submit_assignment").label("action"),
        facts.c.record_kind, facts.c.record_no, facts.c.quantity, facts.c.created_at.label("occurred_at"),
        facts.c.task_id,
    ).join(OperationTask, OperationTask.id == facts.c.task_id).outerjoin(steps, and_(
        steps.c.process_set_id == OperationTask.process_set_id, steps.c.process_code == facts.c.process_code,
    )).where(facts.c.inspection_no.is_(None), facts.c.inspection_result_no.is_(None), submit,
            record_visibility(session, actor, facts.c.record_kind, facts.c.record_no))
    queries.append(query)
    if actor.department_code == "qc" and p.QC_ASSIGN in actor.permissions:
        queries.append(_row("assign_inspection", "inspection", facts.c.inspection_no, facts.c.inspection_received_quantity,
                            facts.c.inspection_received_at, facts.c.qc_task_id).where(
            facts.c.inspection_received_at.is_not(None), facts.c.quality_assignment_no.is_(None),
            record_visibility(session, actor, literal("inspection"), facts.c.inspection_no),
        ))
    if actor.department_code == "qc" and {p.QC_INSPECT, p.QC_REINSPECT} & actor.permissions:
        allowed = or_(and_(~facts.c.is_recheck, p.QC_INSPECT in actor.permissions),
                      and_(facts.c.is_recheck, p.QC_REINSPECT in actor.permissions))
        queries.append(_row("record_inspection_result", "quality_assignment", facts.c.quality_assignment_no,
                            facts.c.inspection_received_quantity, facts.c.quality_assigned_at, facts.c.qc_task_id).where(
            facts.c.quality_assignment_no.is_not(None), facts.c.inspection_result_no.is_(None),
            allowed, record_visibility(session, actor, literal("inspection"), facts.c.inspection_no),
        ))
    if actor.department_code == "qc" and p.RETURN_CREATE in actor.permissions:
        claimed = select(MaterialMoveLine.id).where(
            MaterialMoveLine.inspection_result_no == facts.c.inspection_result_no,
        )
        amount = case((and_(facts.c.inspection_type == "process",
                            ~claimed.where(MaterialMoveLine.result_type == "passed").exists()),
                       facts.c.passed_quantity), else_=0) + case((
            ~claimed.where(MaterialMoveLine.result_type == "repair").exists(), facts.c.repair_quantity,
        ), else_=0)
        queries.append(_row("open_return_transfer", "inspection_result", facts.c.inspection_result_no,
                            amount, facts.c.result_at, facts.c.qc_task_id).where(
            facts.c.inspection_no.is_not(None), facts.c.inspection_result_no.is_not(None), amount > 0,
            record_visibility(session, actor, literal("inspection_result"), facts.c.inspection_result_no),
        ))
    for kind, action, grant in (
        ("passed", "open_passed_handoff", p.QC_IN),
        ("scrap", "open_scrap_handoff", p.QC_SCRAP),
    ):
        if actor.department_code == "qc":
            if grant not in actor.permissions:
                continue
        elif kind != "scrap" or p.SCRAP_IN not in actor.permissions:
            continue
        scope = facts.c.inspection_type.in_(("main", "freeze")) if grant == p.QC_IN else True
        amount = getattr(facts.c, f"{kind}_quantity")
        claimed = select(MaterialMoveLine.id).where(
            MaterialMoveLine.inspection_result_no == facts.c.inspection_result_no,
            MaterialMoveLine.result_type == kind,
        ).exists()
        queries.append(_row(action, "inspection_result", facts.c.inspection_result_no, amount,
                            facts.c.result_at, func.coalesce(facts.c.qc_task_id, facts.c.task_id)).where(
            facts.c.inspection_result_no.is_not(None), amount > 0, ~claimed, scope,
            record_visibility(session, actor, literal("inspection_result"), facts.c.inspection_result_no),
        ))
    if p.REPAIR_ASSIGN in actor.permissions:
        returned = select(MaterialMove.no).join(
            MaterialMoveLine, MaterialMoveLine.move_no == MaterialMove.no,
        ).where(MaterialMoveLine.inspection_result_no == facts.c.inspection_result_no,
                MaterialMove.move_type == "return_transfer", MaterialMoveLine.result_type == "repair", MaterialMove.received_at.is_not(None)).exists()
        allocated = select(func.coalesce(func.sum(Repair.quantity), 0)).where(
            Repair.source_inspection_result_no == facts.c.inspection_result_no,
        ).correlate(facts).scalar_subquery()
        remaining = func.coalesce(returned_quantity(facts.c.inspection_result_no, "repair"),
                                  facts.c.repair_quantity) - allocated
        queries.append(_row("create_repair", "inspection_result", facts.c.inspection_result_no,
                            remaining, facts.c.result_at, facts.c.task_id).where(
            remaining > 0, or_(facts.c.inspection_no.is_(None), returned),
            record_visibility(session, actor, literal("inspection_result"), facts.c.inspection_result_no),
        ))
    if actor.department_code != "qc" and p.HANDOFF_CREATE in actor.permissions:
        queries.append(_row("review_operation_transfer", "inspection_result", facts.c.inspection_result_no,
                            func.coalesce(returned_quantity(facts.c.inspection_result_no, "passed"),
                                          facts.c.passed_quantity), facts.c.result_at, facts.c.task_id).join(
            tasks, tasks.c.id == facts.c.task_id,
        ).where(facts.c.passed_quantity > 0, tasks.c.status == "published", ~tasks.c.frozen,
                _completed_material(facts, actor),
                record_visibility(session, actor, literal("inspection_result"), facts.c.inspection_result_no)))
    return queries


def _sales(actor):
    if not {p.SALES_RECORDS, p.WAREHOUSE_SALE_CONFIRM} <= actor.permissions:
        return []
    sale = SalesShipment
    orders = order_dates_projection()
    quantity = select(func.sum(SalesShipmentLine.quantity)).where(
        SalesShipmentLine.shipment_no == sale.no,
    ).correlate(sale).scalar_subquery()
    query = _row("confirm_sale", "sales_shipment", sale.no, quantity, sale.created_at).join(
        orders, orders.c.order_no == sale.order_no,
    ).where(shipment_visibility(actor), sale.confirmed_at.is_(None), orders.c.status == "published")
    return [query]


def list_workbench_todos(session, actor, *, page_number=None, cursor=None, limit=50, record_kind=None):
    p.require_grant(actor.permissions, p.TODO_VIEW, p.QC_INSPECT, p.QC_REINSPECT)
    if actor.actor_role != "production" or not actor.department_code:
        raise DomainError("todo_department_required", "请使用负责部门账户查看待办", status_code=403)
    tasks = task_plan_statement(*OperationTask.__table__.c).subquery()
    queries = _execution(session, actor, tasks)
    queries += _handoffs(session, actor, tasks) + _requests(session, actor, tasks) + _sales(actor)
    if not queries:
        return {"data": [], "total": 0, "next_cursor": None}
    facts = union_all(*queries).subquery()
    query = select(facts).where(facts.c.quantity > 0)
    if record_kind is not None:
        query = query.where(facts.c.record_kind == record_kind)
    rows, following, total = read_list_page(session, query, ("occurred_at", "record_kind", "record_no", "action"),
                                 page_number=page_number, cursor=cursor, limit=limit)
    return {"data": rows, "total": total, "next_cursor": following}
