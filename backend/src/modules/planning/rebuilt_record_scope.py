"""SQL ownership predicates shared by current material, audit, documents and reports."""

from sqlalchemy import and_, or_, select

from modules.engineering.node_api import covered_workshop_codes, permitted_nodes
from modules.organization.planning_catalog import shared_worker_scope, staff_labels_projection, staff_scope
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    Inspection,
    InspectionResult,
    OperationTask,
    ProcessingRecord,
    QualityAssignment,
    Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    MaterialRequest,
    SalesShipment,
    StockInOperation,
    StockSourceBalance,
)
from modules.planning.persistence_rebuilt_ledger import (
    OperationLedger,
    OperationLedgerLine,
)
from modules.planning.rebuilt_material_queries import (
    handoff_scope,
)
from modules.planning.rebuilt_material_queries import request_scope
from modules.planning.rebuilt_shipment_queries import shipment_visibility
from modules.planning.rebuilt_stamp_input import stamp_input_lines
from modules.planning.rebuilt_warehouse_scope import inventory_record_scope


def _grants(session, actor):
    key = (actor.actor_id, actor.actor_role, actor.position, repr(actor.evidence_scope()))
    scopes = session.info.setdefault("planning_read_scopes", {})
    if key not in scopes:
        scopes[key] = (permitted_nodes(session, actor.scope), covered_workshop_codes(session, actor.scope))
    return scopes[key]


def task_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    return and_(OperationTask.department_code == actor.department_code,
                OperationTask.operation_node_code.in_(_grants(session, actor)[0] or ()))


def assignment_visibility(session, actor, model=Assignment):
    if actor.actor_role == "planner":
        return True
    places = staff_labels_projection("processes")
    return and_(
        select(OperationTask.id).where(OperationTask.id == model.task_id, task_visibility(session, actor)).exists(),
        shared_worker_scope(actor.department_code, _grants(session, actor)[1], model.process_code, model.worker_code),
        model.process_code.in_(select(places.c.code).where(
            staff_scope(places.c, actor.department_code, _grants(session, actor)[1]),
        )),
    ) if actor.actor_role == "production" else False


def inspection_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    if actor.department_code == "qc":
        return and_(Inspection.sent_at.is_not(None), Inspection.inspection_workshop_code.in_(_grants(session, actor)[1]))
    main = select(OperationTask.id).where(
        OperationTask.id == Inspection.task_id, task_visibility(session, actor),
    ).correlate(Inspection).exists()
    process = select(Assignment.no).join(ProcessingRecord, ProcessingRecord.assignment_no == Assignment.no).where(
        ProcessingRecord.no == Inspection.processing_record_no, assignment_visibility(session, actor),
    ).correlate(Inspection).exists()
    return or_(and_(Inspection.inspection_type.in_(("main", "freeze")), main),
               and_(Inspection.inspection_type == "process", process))


def processing_visibility(session, actor):
    if actor.actor_role == "production" and actor.department_code == "qc":
        return select(Inspection.no).where(Inspection.processing_record_no == ProcessingRecord.no,
                                           inspection_visibility(session, actor)).exists()
    return or_(
        select(Assignment.no).where(Assignment.no == ProcessingRecord.assignment_no,
                                    assignment_visibility(session, actor)).correlate(ProcessingRecord).exists(),
        select(Repair.no).where(Repair.no == ProcessingRecord.repair_no,
                                assignment_visibility(session, actor, Repair)).correlate(ProcessingRecord).exists(),
    )


def result_visibility(session, actor):
    inspected = select(Inspection.no).where(
        Inspection.no == InspectionResult.inspection_no, inspection_visibility(session, actor),
    ).correlate(InspectionResult).exists()
    if actor.department_code == "qc":
        return inspected
    direct = select(ProcessingRecord.no).where(
        ProcessingRecord.no == InspectionResult.processing_record_no, processing_visibility(session, actor),
    ).correlate(InspectionResult).exists()
    return or_(inspected, and_(InspectionResult.inspection_no.is_(None), direct))


def direct_transfer_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    relation = select(MaterialMoveLine.id).join(
        InspectionResult, InspectionResult.no == MaterialMoveLine.inspection_result_no,
    ).where(MaterialMoveLine.move_no == MaterialMove.no, result_visibility(session, actor))
    if actor.department_code == "qc":
        return and_(MaterialMove.from_department_code == "qc", relation.exists())
    return and_(MaterialMove.sent_at.is_not(None), MaterialMove.to_department_code == actor.department_code,
                relation.exists())


def handoff_visibility(session, actor, *, side=None):
    condition = or_(
        and_(MaterialMove.move_type.in_(("requisition", "operation_transfer", "warehouse_in", "scrap_in")), handoff_scope(session, actor, side=side)),
        and_(MaterialMove.move_type == "return_transfer",
             direct_transfer_visibility(session, actor)),
    )
    if side is not None and actor.actor_role == "production":
        department = MaterialMove.from_department_code if side == "sender" else MaterialMove.to_department_code
        condition = and_(condition, department == actor.department_code)
    return condition


def record_visibility(session, actor, kind, number):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role == "business":
        return and_(kind == "sales_shipment", select(SalesShipment.no).where(
            SalesShipment.no == number, shipment_visibility(actor),
        ).exists())
    conditions = []
    if actor.department_code == "warehouse":
        conditions.append(inventory_record_scope(actor, kind, number))
    if actor.department_code == "stamp":
        inputs = stamp_input_lines()
        conditions.append(and_(kind == "stamp_input", select(inputs.c.task_id).join(
            OperationTask, OperationTask.id == inputs.c.task_id,
        ).where(inputs.c.ledger_no == number, task_visibility(session, actor)).correlate_except(
            inputs, OperationTask,
        ).exists()))
    direct = (
        ("inspection", Inspection, inspection_visibility(session, actor)),
        ("processing_record", ProcessingRecord, processing_visibility(session, actor)),
        ("material_move", MaterialMove, handoff_visibility(session, actor)),
        ("material_request", MaterialRequest, request_scope(session, actor)),
    )
    for name, model, scope in direct:
        conditions.append(and_(kind == name, select(model.no).where(model.no == number, scope).exists()))
    assignment_scope = assignment_visibility(session, actor)
    if actor.department_code == "qc":
        assignment_scope = select(ProcessingRecord.no).where(
            ProcessingRecord.assignment_no == Assignment.no, processing_visibility(session, actor),
        )
        assignment_scope = assignment_scope.exists()
    conditions.append(and_(kind == "assignment", select(Assignment.no).where(
        Assignment.no == number, assignment_scope,
    ).exists()))
    repair_scope = assignment_visibility(session, actor, Repair)
    if actor.department_code == "qc":
        repair_scope = select(ProcessingRecord.no).where(
            ProcessingRecord.repair_no == Repair.no, processing_visibility(session, actor),
        ).exists()
    conditions.append(and_(kind == "repair", select(Repair.no).where(Repair.no == number, repair_scope).exists()))
    for name, model, link in (
        ("quality_assignment", QualityAssignment, select(Inspection.no).where(
            Inspection.no == QualityAssignment.inspection_no, inspection_visibility(session, actor),
        ).exists()),
        ("inspection_result", InspectionResult, result_visibility(session, actor)),
    ):
        conditions.append(and_(kind == name, select(model.no).where(model.no == number, link).exists()))
    conditions.append(and_(kind == "sales_shipment", select(SalesShipment.no).where(
        SalesShipment.no == number, shipment_visibility(actor),
    ).exists()))
    return or_(*conditions)


def operation_stock_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    sources = select(StockSourceBalance.source_ledger_line_id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).join(OperationLedger, OperationLedger.no == OperationLedgerLine.ledger_no).where(
        StockSourceBalance.stock_in_operation_id == StockInOperation.id,
        StockSourceBalance.remaining_quantity > 0,
        record_visibility(session, actor, OperationLedger.record_kind, OperationLedger.record_no),
    ).exists()
    if actor.department_code != "qc":
        visible_task = select(OperationTask.id).where(
            OperationTask.id == StockInOperation.task_id, task_visibility(session, actor),
        ).correlate(StockInOperation).exists()
        sources = and_(visible_task, sources)
    return and_(StockInOperation.department_code == actor.department_code, sources)


def document_scope(session, actor, head, *, side=None):
    moves = select(MaterialMove.no).where(handoff_visibility(session, actor, side=side))
    inspections = select(Inspection.no).where(inspection_visibility(session, actor))
    scope = or_(and_(head.move_type != "inspection", head.no.in_(moves)),
                and_(head.move_type == "inspection", head.no.in_(inspections)))
    if side and actor.actor_role == "production":
        department = head.from_department_code if side == "sender" else head.to_department_code
        scope = and_(scope, department == actor.department_code)
    return scope
