"""Paged immutable evidence and one-hop material edges, without reversal behavior."""

from sqlalchemy import func, or_, select

from modules.errors import DomainError
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.rebuilt_warehouse_transfer import transfer_routes
from modules.planning.rebuilt_manual_stock import manual_stock_bin
from modules.planning.rebuilt_purchase_facts import purchase_lines
from modules.planning.persistence_rebuilt_execution import (
    Assignment, Inspection, InspectionResult, OperationTask, ProcessingRecord, QualityAssignment, Repair,
)
from modules.planning.persistence_rebuilt_inventory import MaterialMove, MaterialRequest
from modules.planning.rebuilt_handoff_queries import material_document_lines
from modules.planning.persistence_rebuilt_ledger import (
    MaterialStockConsumption,
    OperationLedger,
    OperationLedgerLine,
)
from modules.planning.rebuilt_ledger_feed import ledger_query, read_record_operations
from modules.planning.rebuilt_read_paging import read_page


def require_visible_operation(session, actor, number):
    row = session.execute(ledger_query(session, actor).where(OperationLedger.no == number)).mappings().one_or_none()
    if row is None:
        raise DomainError("operation_not_found", "流水不存在或无权查看", status_code=404)
    return dict(row)


def _staff_name(session, catalog, code):
    labels = staff_labels_projection(catalog)
    return session.scalar(select(labels.c.name).where(labels.c.code == code))


def _operation_context(session, header):
    kind, number = header["record_kind"], header["record_no"]
    info = {}
    if kind == "warehouse_transfer":
        row = transfer_routes(session, [number]).one()
        return {"flows": [{"source_bin": row.source_bin, "target_bin": row.target_bin, "item_code": row.item_code,
                           "quantity": int(row.quantity), "source_operation": None, "target_operation": None}]}
    if kind == "manual_stock":
        location = manual_stock_bin(session, number)
        return {"warehouse_code": location.code, "warehouse_name": location.name}
    if kind == "purchase_receipt":
        lines = purchase_lines().c
        return dict(session.execute(select(
            lines.purchase_no, lines.quantity.label("purchased"), lines.received,
            lines.quantity_delta.label("accepted"), lines.returned, lines.warehouse_code, lines.note,
        ).where(lines.ledger_no == number)).mappings().one())
    if kind == "material_move":
        move = session.get(MaterialMove, number)
        info.update(source=move.from_department_code, destination=move.to_department_code, request_no=move.request_no)
        fields = ("item_code", "source_operation", "target_operation", "source_bin", "target_bin", "quantity")
        info["flows"] = [{key: row[key] for key in fields}
                         for row in material_document_lines(session, [number])[number]]
        return info
    if kind == "material_request":
        request = session.get(MaterialRequest, number)
        return {"source_bin": request.warehouse_code,
                "target_operation": session.get(OperationTask, request.target_task_id).operation_node_code}

    result = session.get(InspectionResult, number) if kind == "inspection_result" else None
    if result:
        info.update(passed=result.passed_quantity, repair=result.repair_quantity,
                    scrap=result.scrap_quantity, lost=result.lost_quantity)
    quality_no = number if kind == "quality_assignment" else result.quality_assignment_no if result else None
    quality = session.get(QualityAssignment, quality_no) if quality_no else None
    if quality:
        info["inspector"] = _staff_name(session, "workers", quality.inspector_worker_code)
        info["inspection_no"] = quality.inspection_no
    inspection = session.get(Inspection, number) if kind == "inspection" else None
    if inspection:
        info.update(source_operation=session.get(OperationTask, inspection.task_id).operation_node_code,
                    target_operation=inspection.qc_node_code)
    record_no = number if kind == "processing_record" else None
    if inspection or result:
        record_no = (inspection or result).processing_record_no
    if record_no:
        record = session.get(ProcessingRecord, record_no)
        if header["action_kind"] in {"inspection_send", "direct_result_record"}:
            info.update(settlement_no=record.created_ledger_no, processing_no=record.no)
        kind, number = ("repair", record.repair_no) if record.repair_no else ("assignment", record.assignment_no)
    if kind in {"assignment", "repair"}:
        job = session.get(Assignment if kind == "assignment" else Repair, number)
        info.update(worker=_staff_name(session, "workers", job.worker_code),
                    process=_staff_name(session, "processes", job.process_code))
    return info


def read_operation_detail(session, actor, number, *, after_line_no=0, limit=100):
    header = require_visible_operation(session, actor, number)
    rows = [dict(row) for row in session.execute(select(
        *OperationLedgerLine.__table__.c,
    ).where(OperationLedgerLine.ledger_no == number, OperationLedgerLine.line_no > after_line_no).order_by(
        OperationLedgerLine.line_no,
    ).limit(limit + 1)).mappings()]
    page = rows[:limit]
    ids = {row["id"] for row in page}
    counts = {}
    for field, label in ((MaterialStockConsumption.consumer_ledger_line_id, "source_edge_count"),
                         (MaterialStockConsumption.output_ledger_line_id, "produced_from_edge_count")):
        counts[label] = dict(session.execute(select(field, func.count()).where(field.in_(ids)).group_by(field)).all())
    for row in page:
        row.update({key: values.get(row["id"], 0) for key, values in counts.items()})
    return {"data": {
        **header, "context": _operation_context(session, header), "lines": page,
        "next_line_no": page[-1]["line_no"] if len(rows) > limit else None,
    }}


def read_material_trace(session, actor, line_id, *, direction, after_edge_id=0, limit=100):
    if direction not in {"sources", "consumers"}:
        raise DomainError("material_trace_direction_invalid", "追溯方向无效", status_code=422)
    line = session.get(OperationLedgerLine, line_id)
    if line is None or line.quantity_delta == 0:
        raise DomainError("material_trace_line_invalid", "请选择真实实物流水行", status_code=404)
    require_visible_operation(session, actor, line.ledger_no)
    edge = MaterialStockConsumption
    condition = (or_(edge.consumer_ledger_line_id == line_id, edge.output_ledger_line_id == line_id)
                 if direction == "sources" else edge.source_ledger_line_id == line_id)
    rows, following = read_page(session, select(*edge.__table__.c).where(condition, edge.id > after_edge_id),
                                 ("id",), limit=limit)
    # This endpoint uses a numeric edge cursor; no unbounded recursive expansion is performed.
    return {"data": rows, "next_after_edge_id": rows[-1]["id"] if following else None}


def read_operation_trace(session, actor, kind, number, *, cursor=None, limit=50):
    return read_record_operations(session, actor, kind, number, cursor=cursor, limit=limit)
