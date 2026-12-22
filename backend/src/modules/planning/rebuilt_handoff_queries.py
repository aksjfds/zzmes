"""Authorized business documents and their pending actions."""

from collections import defaultdict

from domain import permissions as p
from domain.material_moves import handoff_state
from sqlalchemy import and_, func, literal, or_, select, tuple_
from sqlalchemy.orm import aliased

from modules.engineering.node_api import operation_nodes
from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.rebuilt_document_feed import document_headers, document_lines
from modules.planning.persistence_rebuilt_execution import (
    Assignment, Inspection, InspectionResult, OperationTask, ProcessingRecord, Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove, MaterialMoveLine, SalesShipment, Stock, StockInOperation, StockInWarehouse, WarehouseBin,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedger
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_material_queries import handoff_scope, require_material_reader
from modules.planning.rebuilt_read_paging import numbered_query
from modules.planning.rebuilt_shipment_queries import shipment_query, shipment_rows
from modules.planning.rebuilt_record_scope import direct_transfer_visibility, inspection_visibility

ORDINARY_KINDS = tuple(p.ORDINARY_RECEIVE)
QC_KINDS = ("passed_transfer", "repair_transfer")
INSPECTION_READ = (p.QC_RECEIVE, p.QC_HISTORY, p.GRIND_ISSUE, p.MAIN_INSPECTION, p.REPAIR_RETURN, p.STAMP_REINSPECT)
OPEN_KINDS = {
    p.REQUEST_TICKET: ("requisition",),
    p.HANDOFF_CREATE: ("operation_transfer",),
    p.SCRAP_IN: ("scrap_in",),
    p.QC_IN: ("warehouse_in",),
    p.QC_SCRAP: ("scrap_in",),
}


def _state(row):
    if row.reversed_by:
        return "cancelled"
    return handoff_state(row)


def _qc_assignments(session, heads):
    numbers = [row.no for row in heads if row.move_type in QC_KINDS]
    if not numbers:
        return {}
    references = select(
        MaterialMoveLine.move_no, ProcessingRecord.assignment_no,
        MaterialMoveLine.inspection_result_no, MaterialMoveLine.result_type,
    ).select_from(MaterialMoveLine).join(
        InspectionResult, InspectionResult.no == MaterialMoveLine.inspection_result_no,
    ).outerjoin(ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no).where(
        MaterialMoveLine.move_no.in_(numbers),
    ).distinct()
    assignments = {}
    for number, assignment, _, _ in session.execute(references):
        if number in assignments:
            raise DomainError("qc_transfer_result_ambiguous", "同张直接交接关联了不同结果类别")
        assignments[number] = assignment
    return assignments


def document_actions(actor, row, *, receiver_scope):
    if row.reversed_by or row.received_at or actor.actor_role != "production" or actor.position not in {"clerk", "supervisor"}:
        return False, False, False
    permission = {
        **p.ORDINARY_RECEIVE,
        "inspection": p.QC_RECEIVE, "passed_transfer": p.TRANSFER_CONFIRM, "repair_transfer": p.REPAIR_RECEIVE,
    }[row.move_type]
    receiver = (actor.department_code == row.to_department_code and permission in actor.permissions
                and (row.move_type not in ORDINARY_KINDS or receiver_scope))
    sender = actor.department_code == row.from_department_code and (
        actor.position == "supervisor" or actor.actor_id == row.created_by
    )
    can_cancel = p.HANDOFF_CANCEL in actor.permissions
    if row.sent_at is None:
        return sender and p.HANDOFF_SEND in actor.permissions, False, sender and can_cancel
    return False, receiver, (sender or receiver) and can_cancel


def receiver_numbers(session, actor, heads):
    numbers = [row.no for row in heads if row.move_type in ORDINARY_KINDS and row.to_department_code == actor.department_code]
    if not numbers:
        return set()
    return set(session.scalars(select(MaterialMove.no).where(
        MaterialMove.no.in_(numbers), handoff_scope(session, actor, side="receiver"),
    )))


def material_document_lines(session, numbers):
    lines = defaultdict(list)
    line_fields = (
        "id", "line_no", "stock_id", "target_stock_id", "source_stock_in_operation_id",
        "source_stock_in_warehouse_id", "target_task_id", "target_warehouse_code", "target_progress_id",
        "quantity", "received_quantity", "request_item_id", "inspection_result_no", "result_type",
    )
    rows = document_lines()
    line = rows.c
    labels = material_labels_projection()
    source, target = aliased(OperationTask), aliased(OperationTask)
    origin, destination = aliased(WarehouseBin), aliased(WarehouseBin)
    plans = task_plan_statement(OperationTask.id).subquery()
    query = select(
        line.move_no, *(getattr(line, field) for field in line_fields),
        Stock.item_code, Stock.product_code, Stock.version, Stock.edition,
        labels.c.item_name, labels.c.product_name, plans.c.plan_no, func.coalesce(plans.c.frozen, False).label("frozen"),
        source.operation_node_code.label("source_operation"), target.operation_node_code.label("target_operation"),
        origin.name.label("source_bin"), destination.name.label("target_bin"),
        Inspection.qc_node_code.label("result_qc"),
        Inspection.no.label("inspection_no"),
    ).select_from(rows).join(Stock, Stock.id == line.stock_id).outerjoin(labels, and_(
        labels.c.product_code == Stock.product_code, labels.c.version == Stock.version, labels.c.item_code == Stock.item_code,
    )).outerjoin(StockInOperation, StockInOperation.id == line.source_stock_in_operation_id).outerjoin(
        source, source.id == StockInOperation.task_id,
    ).outerjoin(target, target.id == line.target_task_id).outerjoin(
        plans, plans.c.id == func.coalesce(source.id, target.id),
    ).outerjoin(StockInWarehouse, StockInWarehouse.id == line.source_stock_in_warehouse_id).outerjoin(
        origin, origin.code == StockInWarehouse.warehouse_code,
    ).outerjoin(destination, destination.code == line.target_warehouse_code).outerjoin(
        InspectionResult, InspectionResult.no == line.inspection_result_no,
    ).outerjoin(Inspection, Inspection.no == InspectionResult.inspection_no).where(
        line.move_no.in_(numbers),
    ).order_by(line.move_no, line.line_no)
    grouped = {}
    for result in session.execute(query).mappings():
        details = dict(result)
        number = details.pop("move_no")
        key = (number, details["source_stock_in_operation_id"], details["source_stock_in_warehouse_id"],
               details["target_stock_id"], details["target_task_id"], details["target_warehouse_code"],
               details["target_progress_id"])
        if key not in grouped:
            grouped[key] = details
            lines[number].append(details)
            continue
        row = grouped[key]
        row["quantity"] += details["quantity"]
        if row["received_quantity"] is not None:
            row["received_quantity"] += details["received_quantity"]
        for field in ("inspection_result_no", "request_item_id", "result_qc", "inspection_no"):
            if row[field] != details[field]:
                row[field] = None
    return lines


def _document_rows(session, actor, heads):
    if not heads:
        return []
    receipts = [row.received_ledger_no for row in heads if row.received_ledger_no]
    notes = dict(session.execute(select(OperationLedger.no, OperationLedger.receipt_note).where(
        OperationLedger.no.in_(receipts),
    )).all()) if receipts else {}
    assignments = _qc_assignments(session, heads)
    numbers = [row.no for row in heads if row.move_type == "inspection"]
    processes = staff_labels_projection("processes")
    workers = staff_labels_projection("workers")
    inspections = {item.no: item for item in session.execute(select(
        Inspection.no, Inspection.inspection_type, Inspection.qc_node_code,
        ProcessingRecord.assignment_no, processes.c.name.label("process_name"), workers.c.name.label("worker_name"),
    ).outerjoin(ProcessingRecord, ProcessingRecord.no == Inspection.processing_record_no).outerjoin(
        Assignment, Assignment.no == ProcessingRecord.assignment_no,
    ).outerjoin(Repair, Repair.no == ProcessingRecord.repair_no).outerjoin(
        processes, processes.c.code == func.coalesce(Repair.process_code, Assignment.process_code),
    ).outerjoin(
        workers, workers.c.code == func.coalesce(Repair.worker_code, Assignment.worker_code),
    ).where(
        Inspection.no.in_(numbers),
    ))} if numbers else {}
    lines = material_document_lines(session, [row.no for row in heads])
    fields = (
        "no", "request_no", "from_department_code", "to_department_code",
        "created_at", "sent_at", "received_at",
    )
    result = []
    receivers = receiver_numbers(session, actor, heads)
    for row in heads:
        send, confirm, cancel = document_actions(actor, row, receiver_scope=row.no in receivers)
        item = inspections.get(row.no)
        result.append({
            **{field: getattr(row, field) for field in fields},
            "issuer_id": row.sent_by or row.created_by, "receiver_id": row.received_by,
            "document_type": row.move_type, "state": _state(row),
            "can_send": send, "can_confirm": confirm, "can_cancel": cancel,
            "assignment_no": item.assignment_no if item else assignments.get(row.no),
            "qc_node_code": item.qc_node_code if item else None, "process_name": item.process_name if item else None,
            "inspection_type": item.inspection_type if item else None,
            "worker_name": item.worker_name if item else None,
            "lines": lines[row.no], "receipt_note": notes.get(row.received_ledger_no),
        })
    return result


def visible_document(session, actor, number):
    feed = document_headers()
    return session.execute(select(feed).where(
        feed.c.no == number, document_visibility(session, actor, True, feed.c),
    )).one_or_none()


def _scan_destination(session, actor, number):
    grants = (p.HANDOFF_VIEW, p.HISTORY_VIEW, *p.ORDINARY_RECEIVE.values(), *OPEN_KINDS,
              p.QC_RECEIVE, p.QC_HISTORY, p.TRANSFER_CONFIRM, p.REPAIR_RECEIVE)
    if (actor.actor_role != "production" or not actor.department_code
            or not actor.permissions.intersection(grants)):
        return None

    head = document_headers()
    line = MaterialMoveLine
    query = select(
        WarehouseBin.name, func.coalesce(Inspection.qc_node_code, OperationTask.operation_node_code),
    ).select_from(head).outerjoin(
        Inspection, Inspection.no == head.c.no,
    ).outerjoin(line, line.move_no == head.c.no).outerjoin(
        WarehouseBin, WarehouseBin.code == line.target_warehouse_code,
    ).outerjoin(OperationTask, OperationTask.id == line.target_task_id).where(
        head.c.no == number, head.c.sent_at.is_not(None), head.c.received_at.is_(None),
        head.c.reversed_by.is_(None),
    ).distinct()
    destinations = session.execute(query).all()
    if not destinations:
        return None
    nodes = operation_nodes(session) if any(not name for name, _ in destinations) else {}
    labels = {name or nodes[code]["name"] + "工序" for name, code in destinations if name or code in nodes}
    return "、".join(sorted(labels))


def read_material_document(session, actor, number, *, scan=False):
    row = visible_document(session, actor, number)
    if row is None:
        if scan:
            destination = _scan_destination(session, actor, number)
            if destination:
                raise DomainError("scan_destination", f"请将物料移交到{destination}", status_code=404)
        raise DomainError("document_missing", "单据不存在或无权查看", status_code=404)
    return {"data": _document_rows(session, actor, [row])[0]}


def _document_scope(session, actor, head, *, full, qc, stamp=False):
    scopes = []
    if full:
        scopes.append(and_(MaterialMove.move_type.in_(ORDINARY_KINDS), handoff_scope(session, actor)))
    elif actor.actor_role == "production":
        opening = [kind for grant, kinds in OPEN_KINDS.items() if grant in actor.permissions for kind in kinds]
        if opening:
            scopes.append(and_(
                MaterialMove.created_by == actor.actor_id, MaterialMove.from_department_code == actor.department_code,
                MaterialMove.move_type.in_(opening), handoff_scope(session, actor),
            ))
        receipts = [kind for kind, grant in p.ORDINARY_RECEIVE.items() if grant in actor.permissions]
        if receipts:
            scopes.append(and_(MaterialMove.move_type.in_(receipts), handoff_scope(session, actor, side="receiver")))
    if qc:
        direct_types = {
            "passed_transfer": (p.QC_GOOD, p.TRANSFER_CONFIRM),
            "repair_transfer": (p.QC_REPAIR_ORIGINAL, p.REPAIR_RECEIVE),
        }
        kinds = [kind for kind, grants in direct_types.items()
                 if full or actor.permissions.intersection((*grants, p.QC_HISTORY))]
        if kinds:
            scopes.append(and_(MaterialMove.move_type.in_(kinds), direct_transfer_visibility(session, actor)))
    visible = []
    if scopes:
        moves = select(MaterialMove.no).where(or_(*scopes))
        visible.append(and_(head.move_type != "inspection", head.no.in_(moves)))
    ticket_reader = full or actor.permissions.intersection(INSPECTION_READ)
    if qc and (stamp or ticket_reader):
        tickets = select(Inspection.no).where(inspection_visibility(session, actor))
        if not ticket_reader:
            tickets = tickets.join(OperationLedger, OperationLedger.no == Inspection.created_ledger_no).where(
                OperationLedger.action_kind == "stamp_output", Inspection.created_by == actor.actor_id,
            )
        visible.append(and_(head.move_type == "inspection", head.no.in_(tickets)))
    return or_(False, *visible)


def document_visibility(session, actor, include_qc, head, *, allow_sales_only=False, pending_only=False):
    production = actor.actor_role == "production"
    qc = include_qc and production
    stamp = qc and actor.department_code == "stamp" and p.STAMP_OUTPUT in actor.permissions
    permissions = [p.HANDOFF_VIEW]
    if not pending_only:
        permissions.append(p.HISTORY_VIEW)
    if production:
        permissions.extend((*OPEN_KINDS, *p.ORDINARY_RECEIVE.values()))
    if qc:
        permissions.extend((*p.RESULT_TRANSFER_READ, *INSPECTION_READ))
    if stamp:
        permissions.append(p.STAMP_OUTPUT)
    if allow_sales_only and not actor.permissions.intersection(permissions):
        return False
    require_material_reader(actor, *permissions)
    full = p.HANDOFF_VIEW in actor.permissions
    history = not pending_only and p.HISTORY_VIEW in actor.permissions
    pending = _document_scope(session, actor, head, full=full, qc=qc, stamp=stamp)
    if full and history:
        return pending
    closed = or_(head.reversed_by.is_not(None), head.received_at.is_not(None))
    if not history:
        return and_(~closed, pending)
    past = _document_scope(session, actor, head, full=True, qc=qc)
    return or_(and_(~closed, pending), and_(closed, past))


def _with_shipments(query, head, actor, history, state):
    sale = SalesShipment
    sales = shipment_query(actor, state=state.removeprefix("sales_") if state else None).where(
        sale.reversed_by.is_(None),
    )
    if history is not None:
        sales = sales.where(sale.confirmed_at.is_not(None) if history else sale.confirmed_at.is_(None))
    columns = {"no": sale.no, "move_type": literal("sales_shipment"), "created_at": sale.created_at}
    sales = sales.with_only_columns(*(columns.get(col.key, literal(None, type_=col.type)) for col in head))
    return query.union_all(sales).subquery()


def _handoff_rows(session, actor, heads):
    numbers = [row.no for row in heads if row.move_type == "sales_shipment"]
    if not numbers:
        return _document_rows(session, actor, heads)
    materials = _document_rows(session, actor, [row for row in heads if row.move_type != "sales_shipment"])
    sales = session.scalars(shipment_query(actor).where(SalesShipment.no.in_(numbers))).all()
    rows = {row["no"]: row for row in materials}
    for row in shipment_rows(session, sales):
        rows[row["no"]] = dict(row, document_type="sales_shipment")
    return [rows[head.no] for head in heads]


def list_material_documents(session, actor, *, page_number=None, before_no, limit, state=None, kind=None,
                            include_qc=True, include_sales=False, history=None, descending=True):
    if state in {"confirmed", "cancelled"} or (history is True and not include_sales):
        p.require_grant(actor.permissions, p.HISTORY_VIEW)
    if include_sales:
        if actor.actor_role != "production" or actor.department_code != "warehouse":
            raise DomainError("shipment_reader_denied", "销售出库交接仅限仓库部", status_code=403)
        p.require_grant(actor.permissions, p.SALES_RECORDS)
    feed = document_headers()
    head = feed.c
    query = select(feed).where(document_visibility(
        session, actor, include_qc, head, allow_sales_only=include_sales,
        pending_only=history is False or state in {"pending", "unsent"},
    ))
    if history is not None:
        closed = or_(head.reversed_by.is_not(None), head.received_at.is_not(None))
        query = query.where(closed if history else ~closed)
    if kind is not None:
        query = query.where(head.move_type == kind)
    sales_state = state and state.startswith("sales_")
    if sales_state:
        query = query.where(False)
    elif state == "cancelled":
        query = query.where(head.reversed_by.is_not(None))
    elif state == "unsent":
        query = query.where(head.reversed_by.is_(None), head.sent_at.is_(None))
    elif state:
        query = query.where(head.reversed_by.is_(None), head.sent_at.is_not(None))
        query = query.where(head.received_at.is_(None) if state == "pending" else head.received_at.is_not(None))
    if include_sales and kind in (None, "sales_shipment") and (not state or sales_state):
        feed = _with_shipments(query, head, actor, history, state)
        head = feed.c
        query = select(feed)
    keys = (head.created_at, head.no)
    query, total = numbered_query(session, query, keys, page_number, limit,
                                  descending=descending, has_cursor=before_no is not None)
    if before_no is not None:
        boundary = select(*keys).where(head.no == before_no).correlate(None).scalar_subquery()
        query = query.where(tuple_(*keys) < boundary if descending else tuple_(*keys) > boundary)
    order = [key.desc() if descending else key.asc() for key in keys]
    rows = list(session.execute(query.order_by(*order).limit(limit + 1)))
    return {"data": _handoff_rows(session, actor, rows[:limit]),
            "total": total, "next_before_no": rows[limit - 1].no if len(rows) > limit else None}
