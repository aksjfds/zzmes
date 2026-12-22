"""Read and print actual new-model facts; no user-provided record payload is trusted."""

from decimal import Decimal

from domain import permissions as p
from domain.time import business_iso
from sqlalchemy import and_, func, literal, select

from modules.engineering.rebuilt_planning_api import material_labels_projection
from modules.errors import DomainError
from modules.planning.rebuilt_shipment_queries import shipment_line_query
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    AssignmentItem,
    Inspection,
    InspectionResult,
    InspectionResultOutput,
    InspectionSource,
    OperationTask,
    ProcessingRecord,
    QualityAssignment,
    Repair,
    RepairItem,
    RepairSource,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    MaterialRequest,
    MaterialRequestItem,
    SalesShipment,
    SalesShipmentLine,
    Stock,
    StockInOperation,
    StockInWarehouse,
    WarehouseBin,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedger
from modules.planning.persistence_rebuilt_plans import (
    ProductionPlan,
    ProductionPlanItem,
    StockingPlan,
    StockingPlanItem,
)
from modules.planning.rebuilt_handoff_queries import visible_document
from modules.planning.rebuilt_ledger_feed import HEADER_FIELDS
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_progress_facts import dispatch_facts
from modules.planning.rebuilt_record_scope import record_visibility

_MODELS = {
    "assignment": Assignment, "repair": Repair, "processing_record": ProcessingRecord, "inspection": Inspection,
    "quality_assignment": QualityAssignment, "inspection_result": InspectionResult,
    "material_move": MaterialMove, "material_request": MaterialRequest, "sales_shipment": SalesShipment,
    "production_plan": ProductionPlan, "stocking_plan": StockingPlan,
}
_CHILDREN = {
    "assignment": ((AssignmentItem, "assignment_no", "inputs"),),
    "repair": ((RepairSource, "repair_no", "main_materials"), (RepairItem, "repair_no", "extra_items")),
    "inspection": ((InspectionSource, "inspection_no", "sources"),),
    "inspection_result": ((InspectionResultOutput, "inspection_result_no", "outputs"),),
    "material_move": ((MaterialMoveLine, "move_no", "lines"),),
    "material_request": ((MaterialRequestItem, "request_no", "items"),),
    "sales_shipment": ((SalesShipmentLine, "shipment_no", "lines"),),
    "production_plan": ((ProductionPlanItem, "plan_no", "items"),),
    "stocking_plan": ((StockingPlanItem, "plan_no", "items"),),
}


def _wire(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    return business_iso(value, seconds=True) if hasattr(value, "tzinfo") else value


def _context(session, kind, number, header, children):
    facts = [header, *(row for section in children.values() for row in section)]
    execution_keys = {"assignment": "record_no", "repair": "record_no", "processing_record": "processing_record_no",
                      "inspection": "inspection_no", "quality_assignment": "quality_assignment_no",
                      "inspection_result": "inspection_result_no"}
    context = {}
    if kind in execution_keys:
        dispatch = dispatch_facts()
        query = select(dispatch).where(dispatch.c[execution_keys[kind]] == number)
        if kind in {"assignment", "repair"}:
            query = query.where(dispatch.c.record_kind == kind)
        execution = session.execute(query).mappings().one_or_none()
        if execution is not None:
            context["execution"] = {key: _wire(value) for key, value in execution.items()}
            facts.append(execution)
    stock_ids = {value for row in facts for key, value in row.items()
                 if key in {"stock_id", "output_stock_id", "target_stock_id"} and value is not None}
    task_ids = {value for row in facts for key, value in row.items()
                if key in {"task_id", "qc_task_id", "target_task_id"} and value is not None}
    for name, model in (("operation", StockInOperation), ("warehouse", StockInWarehouse)):
        ids = {row.get(f"source_stock_in_{name}_id") for row in facts} - {None}
        if ids:
            rows = list(session.execute(select(*model.__table__.c).where(model.id.in_(ids))).mappings())
            # Historical location dimensions remain meaningful; current quantities are not document quantities.
            positions = [
                {key: value for key, value in row.items() if key not in {"quantity", "reserved_quantity"}} for row in rows]
            context[f"source_{name}_positions"] = positions
            facts.extend(positions)
            stock_ids.update(row["stock_id"] for row in rows)
            task_ids.update(row["task_id"] for row in rows if "task_id" in row)
    if task_ids:
        tasks = list(session.execute(task_plan_statement(*OperationTask.__table__.c).where(
            OperationTask.id.in_(task_ids),
        )).mappings())
        context["tasks"] = [{key: _wire(value) for key, value in row.items()} for row in tasks]
    if stock_ids:
        labels = material_labels_projection()
        context["stocks"] = [dict(row) for row in session.execute(select(
            Stock.id, Stock.product_code, Stock.version, Stock.edition, Stock.item_code, labels.c.item_name,
        ).join(labels, and_(labels.c.product_code == Stock.product_code, labels.c.version == Stock.version,
                            labels.c.item_code == Stock.item_code)).where(Stock.id.in_(stock_ids))).mappings()]
    for catalog, suffix in (("workers", "worker_code"), ("processes", "process_code")):
        codes = {value for row in facts for key, value in row.items() if key.endswith(suffix) and value is not None}
        labels = staff_labels_projection(catalog)
        context[catalog] = [dict(row) for row in session.execute(select(labels).where(labels.c.code.in_(codes))).mappings()] if codes else []
    bins = {value for row in facts for key, value in row.items() if key.endswith("warehouse_code") and value is not None}
    context["warehouses"] = [dict(row) for row in session.execute(select(*WarehouseBin.__table__.c).where(
        WarehouseBin.code.in_(bins),
    )).mappings()] if bins else []
    return context


def _document_lines(child, reference, number):
    order = child.source_ledger_line_id if child is InspectionSource else child.id
    query = select(*child.__table__.c).where(getattr(child, reference) == number).order_by(order)
    if child in (ProductionPlanItem, StockingPlanItem):
        labels = material_labels_projection()
        code = child.product_code if child is ProductionPlanItem else func.coalesce(child.part_code, child.product_code)
        return query.outerjoin(labels, and_(
            labels.c.product_code == child.product_code, labels.c.version == child.version, labels.c.item_code == code,
        )).add_columns(labels.c.product_name, labels.c.item_name, code.label("item_code"))
    if child is MaterialRequestItem:
        query = query.join(StockInWarehouse, StockInWarehouse.id == child.stock_in_warehouse_id)
        query = query.add_columns(StockInWarehouse.warehouse_code)
        stock_id = StockInWarehouse.stock_id
        labels = material_labels_projection()
        return query.join(Stock, Stock.id == stock_id).join(labels, and_(
            labels.c.product_code == Stock.product_code, labels.c.version == Stock.version,
            labels.c.item_code == Stock.item_code,
        )).add_columns(Stock.product_code, Stock.version, Stock.edition, Stock.item_code, labels.c.item_name)
    elif child is InspectionSource:
        query = query.join(StockInOperation, StockInOperation.id == child.stock_in_operation_id)
        stock_id = StockInOperation.stock_id
    elif child in (AssignmentItem, RepairSource):
        query = query.join(StockInOperation, StockInOperation.id == child.source_stock_in_operation_id)
        stock_id = StockInOperation.stock_id
    elif child in (MaterialMoveLine, RepairItem):
        stock_id = child.stock_id
    else:
        return query
    return query.join(Stock, Stock.id == stock_id).add_columns(Stock.item_code)


def read_business_document(session, actor, kind, number, *, print_requested=False):
    if kind not in _MODELS:
        raise DomainError("document_kind_invalid", "单据类型无效", status_code=422)
    if print_requested:
        p.require_grant(actor.permissions, p.DOCUMENT_PRINT)
    if kind in {"production_plan", "stocking_plan"}:
        if actor.actor_role != "planner":
            raise DomainError("plan_document_denied", "计划单据仅限PMC查看", status_code=403)
        p.require_grant(actor.permissions, p.PLAN_VIEW if kind == "production_plan" else p.PREPARATION_VIEW)
    elif kind in {"material_move", "inspection"}:
        document = visible_document(session, actor, number)
        if document is None or (kind == "inspection") != (document.move_type == "inspection"):
            raise DomainError("business_document_missing", "单据不存在或无权查看", status_code=404)
    elif kind == "sales_shipment":
        p.require_grant(actor.permissions, "sales:view", p.SALES_RECORDS)
    elif kind == "material_request" and actor.actor_role == "production":
        p.require_grant(actor.permissions, p.REQUEST_VIEW)
    elif kind in {"inspection_result", "quality_assignment"} and (
        actor.department_code == "qc" or actor.actor_role == "planner"
    ):
        p.require_grant(actor.permissions, p.QC_HISTORY)
    elif not print_requested:
        p.require_grant(actor.permissions, p.HANDOFF_VIEW, p.HISTORY_VIEW, p.DEPARTMENT_WORK_ORDER_VIEW,
                        p.QC_HISTORY, p.QC_INSPECT, p.QC_REINSPECT, p.DOCUMENT_PRINT)
    model = _MODELS[kind]
    row = session.execute(select(*model.__table__.c).where(
        model.no == number, record_visibility(session, actor, literal(kind), literal(number)),
    )).mappings().one_or_none()
    if row is None:
        raise DomainError("business_document_missing", "单据不存在或无权查看", status_code=404)
    children = {}
    for child, reference, label in _CHILDREN.get(kind, ()):
        if child is SalesShipmentLine:
            query = shipment_line_query([row["order_no"]]).where(SalesShipmentLine.shipment_no == number)
            query = query.join(Stock, Stock.id == StockInWarehouse.stock_id).add_columns(Stock.item_code)
        else:
            query = _document_lines(child, reference, number)
        children[label] = [{key: _wire(value) for key, value in item.items()}
                           for item in session.execute(query).mappings()]
    numbers = {value for key, value in row.items() if key.endswith("_ledger_no") and value is not None}
    events = [dict(event) for event in session.execute(select(
        *(getattr(OperationLedger, field) for field in HEADER_FIELDS),
    ).where(OperationLedger.no.in_(numbers)).order_by(OperationLedger.operated_at, OperationLedger.no)).mappings()]
    return {"data": {"kind": kind, "no": number, "header": {key: _wire(value) for key, value in row.items()},
                     "sections": children, "context": _context(session, kind, number, row, children), "events": events}}
