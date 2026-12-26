"""Business quantities come from document lines, never the sum of both sides of a posting."""

from collections import defaultdict

from sqlalchemy import and_, func, literal, or_, select, tuple_, union_all

from modules.engineering.planning_api import material_labels_projection
from modules.planning.warehouse.manual_stock import warehouse_credit_lines
from modules.planning.purchasing.purchase_facts import purchase_lines
from modules.planning.execution.persistence import (
    Assignment, Inspection, InspectionResult, OperationTask, ProcessingRecord, QualityAssignment, Repair,
)
from modules.planning.materials.persistence import (
    MaterialMove, MaterialMoveLine, MaterialRequest, MaterialRequestItem, PurchaseReceipt, SalesShipmentLine,
    Stock, StockInOperation, StockInWarehouse,
)
from modules.planning.ledger.persistence import OperationLedger, OperationLedgerLine
from modules.planning.plans.persistence import ProductionPlanItem, StockingPlanItem
from modules.planning.plans.queries import task_plan_statement
from modules.planning.execution.stamp_input import stamp_input_lines


def _subjects():
    def item(kind, number, task, stock, quantity):
        kind_column = literal(kind) if isinstance(kind, str) else kind
        return select(kind_column.label("kind"), number.label("number"), task.label("task_id"),
                      stock.label("stock_id"), quantity.label("quantity"))

    stamp = stamp_input_lines().c
    purchase = purchase_lines().c
    credit = warehouse_credit_lines("manual_stock", "warehouse_transfer").c
    move, request, sale = MaterialMoveLine, MaterialRequestItem, SalesShipmentLine
    result = InspectionResult
    total = result.passed_quantity + result.repair_quantity + result.scrap_quantity + result.lost_quantity
    queries = [
        item(credit.action_kind, credit.ledger_no, literal(None), credit.stock_id, credit.quantity_delta),
        item("purchase_receipt", purchase.ledger_no, purchase.task_id, literal(None).cast(Stock.id.type), purchase.quantity_delta),
        item("stamp_input", stamp.ledger_no, stamp.task_id, literal(None), stamp.quantity_delta),
        item("inspection", Inspection.no, Inspection.task_id, Inspection.stock_id, Inspection.quantity),
        item("inspection_result", result.no, result.task_id, result.stock_id, total),
        item("quality_assignment", QualityAssignment.no, Inspection.task_id, Inspection.stock_id,
             OperationLedgerLine.quantity_delta).join_from(
            QualityAssignment, Inspection, Inspection.no == QualityAssignment.inspection_no,
        ).join(OperationLedgerLine, OperationLedgerLine.ledger_no == QualityAssignment.created_ledger_no
               ).where(OperationLedgerLine.quantity_delta > 0),
        item("material_move", move.move_no, func.coalesce(StockInOperation.task_id, move.target_task_id),
             move.stock_id, move.quantity).outerjoin_from(
            move, StockInOperation, StockInOperation.id == move.source_stock_in_operation_id),
        item("material_request", request.request_no, MaterialRequest.target_task_id,
             StockInWarehouse.stock_id, request.quantity).join_from(
            request, MaterialRequest, MaterialRequest.no == request.request_no,
        ).join(StockInWarehouse, StockInWarehouse.id == request.stock_in_warehouse_id),
        item("sales_shipment", sale.shipment_no, literal(None), StockInWarehouse.stock_id, sale.quantity).join_from(
            sale, StockInWarehouse, StockInWarehouse.id == sale.stock_in_warehouse_id),
    ]
    for kind, job, ref in (("assignment", Assignment, ProcessingRecord.assignment_no),
                           ("repair", Repair, ProcessingRecord.repair_no)):
        queries.append(item(kind, job.no, job.task_id, job.output_stock_id, job.quantity))
        # A repair can reference the initial assignment as well as its own dispatch.
        match = job.no == ref
        if job is Assignment:
            match = and_(match, ProcessingRecord.repair_no.is_(None))
        queries.append(item("processing_record", ProcessingRecord.no, job.task_id, job.output_stock_id,
                            job.quantity).join_from(ProcessingRecord, job, match))
    return union_all(*queries).subquery()


def _materials():
    subjects = _subjects()
    ref = subjects.c
    tasks = task_plan_statement(OperationTask.id, OperationTask.item_code, OperationTask.product_code,
                               OperationTask.finishing_code, OperationTask.version).subquery()
    task = tasks.c
    items = select(
        ref.kind, ref.number, task.plan_no, func.coalesce(Stock.product_code, task.product_code).label("product_code"),
        func.coalesce(Stock.finishing_code, task.finishing_code).label("finishing_code"),
        func.coalesce(Stock.version, task.version).label("version"),
        func.coalesce(Stock.item_code, task.item_code).label("item_code"), ref.quantity,
    ).select_from(subjects).outerjoin(tasks, task.id == ref.task_id).outerjoin(Stock, Stock.id == ref.stock_id)
    plans = [
        select(literal(kind), model.plan_no, model.plan_no, model.product_code, model.finishing_code, model.version,
               code, model.quantity)
        for kind, model, code in (("production_plan", ProductionPlanItem, ProductionPlanItem.product_code),
                                  ("stocking_plan", StockingPlanItem,
                                   func.coalesce(StockingPlanItem.part_code, StockingPlanItem.product_code)))
    ]
    return union_all(items, *plans).subquery()


def keyword_match(keyword):
    ledger = OperationLedger
    material = _materials().c
    matches = select(material.kind, material.number).where(or_(*(
        field.icontains(keyword, autoescape=True)
        for field in (material.plan_no, material.product_code, material.item_code)
    )))
    purchases = select(PurchaseReceipt.ledger_no).where(PurchaseReceipt.purchase_no.icontains(keyword, autoescape=True))
    return or_(ledger.no.icontains(keyword, autoescape=True), ledger.record_no.icontains(keyword, autoescape=True),
               and_(ledger.record_kind == "purchase_receipt", ledger.record_no.in_(purchases)),
               tuple_(ledger.record_kind, ledger.record_no).in_(matches))


def _material_rows(session, keys):
    materials = _materials()
    row = materials.c
    labels = material_labels_projection()
    fields = (row.kind, row.number, row.plan_no, row.product_code, row.finishing_code, row.version,
              labels.c.product_name, row.item_code, labels.c.item_name)
    query = select(*fields, func.sum(row.quantity).label("quantity")).select_from(materials).outerjoin(labels, and_(
        labels.c.product_code == row.product_code, labels.c.finishing_code == row.finishing_code, labels.c.item_code == row.item_code,
    )).where(tuple_(row.kind, row.number).in_(keys)).group_by(*fields).order_by(
        row.plan_no, row.product_code, row.finishing_code, row.version, row.item_code,
    )
    grouped = defaultdict(list)
    for entry in session.execute(query):
        grouped[entry.kind, entry.number].append({
            "plan_no": entry.plan_no, "product_code": entry.product_code,
            "finishing_code": entry.finishing_code, "version": entry.version, "product_name": entry.product_name,
            "item_code": entry.item_code, "item_name": entry.item_name,
            "quantity": int(entry.quantity) if entry.quantity is not None else None,
        })
    return grouped


def attach_materials(session, rows):
    keys = {(row["record_kind"], row["record_no"]) for row in rows}
    grouped = _material_rows(session, keys)
    moves = dict(session.execute(select(MaterialMove.no, MaterialMove.move_type).where(
        MaterialMove.no.in_([no for kind, no in keys if kind == "material_move"]),
    )).all())
    line = OperationLedgerLine
    origins = {row.get("original_ledger_no", row["no"]) for row in rows}
    lost = dict(session.execute(select(line.ledger_no, func.sum(line.receipt_lost_quantity)).where(
        line.ledger_no.in_(origins), line.receipt_lost_quantity > 0,
    ).group_by(line.ledger_no)).all())
    for row in rows:
        kind, number = row["record_kind"], row["record_no"]
        items = grouped[kind, number]
        quantity = sum(i["quantity"] for i in items) if items and all(i["quantity"] is not None for i in items) else None
        if kind in {"production_plan", "stocking_plan"}:
            # Plan edits replace the lines. Current plan totals cannot represent historical movements.
            quantity = None
            items = [dict(item, quantity=None) for item in items]
        if quantity is not None:
            quantity -= int(lost.get(row.get("original_ledger_no", row["no"]), 0))
        row.update(materials=items, quantity=quantity, move_type=moves.get(number) if kind == "material_move" else None)
