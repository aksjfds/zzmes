"""SQL ownership predicates shared by current material, audit, documents and reports."""

from sqlalchemy import and_, case, or_, select

from modules.engineering.node_api import covered_workshop_codes, permitted_nodes
from modules.engineering.rebuilt_planning_api import processing_step_references
from modules.organization.planning_catalog import staff_labels_projection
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
    MaterialHandoff,
    MaterialHandoffLine,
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
    handoff_scope as transit_visibility,
)
from modules.planning.rebuilt_material_queries import request_scope
from modules.planning.rebuilt_shipment_queries import shipment_visibility


def _grants(session, actor):
    key = (actor.actor_id, actor.actor_role, actor.position, repr(actor.evidence_scope()))
    scopes = session.info.setdefault("planning_read_scopes", {})
    if key not in scopes:
        scopes[key] = (permitted_nodes(session, actor.scope), covered_workshop_codes(session, actor.scope))
    return scopes[key]


def task_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production" or actor.position == "worker":
        return False
    return and_(OperationTask.department_code == actor.department_code,
                OperationTask.operation_node_code.in_(_grants(session, actor)[0] or ()))


def assignment_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    places = staff_labels_projection("processes")
    return and_(
        select(OperationTask.id).where(OperationTask.id == Assignment.task_id, task_visibility(session, actor)).exists(),
        Assignment.process_code.in_(select(places.c.code).where(
            places.c.workshop_code.in_(_grants(session, actor)[1]),
        )),
    ) if actor.actor_role == "production" and actor.position != "worker" else False


def inspection_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production":
        return False
    if actor.department_code == "qc":
        if actor.position == "worker":
            return select(QualityAssignment.no).where(
                QualityAssignment.inspection_no == Inspection.no,
                QualityAssignment.inspector_worker_code == actor.worker_code,
            ).exists() if actor.worker_code else False
        return Inspection.inspection_workshop_code.in_(_grants(session, actor)[1])
    return select(Assignment.no).join(ProcessingRecord, ProcessingRecord.assignment_no == Assignment.no).where(
        ProcessingRecord.no == Inspection.processing_record_no, assignment_visibility(session, actor),
    ).exists()


def processing_visibility(session, actor):
    if actor.actor_role == "production" and actor.department_code == "qc":
        return select(Inspection.no).where(Inspection.processing_record_no == ProcessingRecord.no,
                                           inspection_visibility(session, actor)).exists()
    return select(Assignment.no).where(Assignment.no == ProcessingRecord.assignment_no,
                                       assignment_visibility(session, actor)).exists()


def direct_transfer_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production" or actor.position == "worker":
        return False
    relation = select(MaterialHandoffLine.id).join(
        InspectionResult, InspectionResult.no == MaterialHandoffLine.inspection_result_no,
    ).join(ProcessingRecord, ProcessingRecord.no == InspectionResult.processing_record_no).join(
        Assignment, Assignment.no == ProcessingRecord.assignment_no,
    ).where(MaterialHandoffLine.handoff_no == MaterialHandoff.no)
    shops = _grants(session, actor)[1]
    if actor.department_code == "qc":
        relation = relation.join(Inspection, Inspection.processing_record_no == ProcessingRecord.no).where(
            Inspection.inspection_workshop_code.in_(shops),
        )
        return and_(MaterialHandoff.from_department_code == "qc", relation.exists())
    steps = processing_step_references()
    code = select(steps.c.process_code).where(
        steps.c.processing_route_id == Assignment.processing_route_id,
        steps.c.step_no == MaterialHandoffLine.target_step_no,
    ).correlate(Assignment, MaterialHandoffLine).scalar_subquery()
    receiving_process = case((MaterialHandoffLine.target_step_no.is_not(None), code), else_=Assignment.process_code)
    places = staff_labels_projection("processes")
    relation = relation.join(OperationTask, OperationTask.id == Assignment.task_id).where(
        task_visibility(session, actor),
        receiving_process.in_(select(places.c.code).where(places.c.workshop_code.in_(shops))),
    )
    return and_(MaterialHandoff.to_department_code == actor.department_code, relation.exists())


def handoff_visibility(session, actor, *, side=None):
    transit = transit_visibility(session, actor)
    sent_inspection = select(Inspection.no).where(
        Inspection.handoff_no == MaterialHandoff.no, inspection_visibility(session, actor),
    ).exists()
    condition = or_(
        and_(MaterialHandoff.transfer_mode == "transit", transit),
        and_(MaterialHandoff.handoff_type == "inspection", sent_inspection),
        and_(MaterialHandoff.handoff_type.in_(("passed_transfer", "repair_transfer")),
             direct_transfer_visibility(session, actor)),
    )
    if side is not None and actor.actor_role == "production":
        department = MaterialHandoff.from_department_code if side == "sender" else MaterialHandoff.to_department_code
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
    direct = (
        ("inspection", Inspection, inspection_visibility(session, actor)),
        ("processing_record", ProcessingRecord, processing_visibility(session, actor)),
        ("material_handoff", MaterialHandoff, handoff_visibility(session, actor)),
        ("material_request", MaterialRequest, request_scope(session, actor)),
    )
    for name, model, scope in direct:
        conditions.append(and_(kind == name, select(model.no).where(model.no == number, scope).exists()))
    assignment_scope = assignment_visibility(session, actor)
    if actor.department_code == "qc":
        assignment_scope = select(ProcessingRecord.no).where(
            ProcessingRecord.assignment_no == Assignment.no, processing_visibility(session, actor),
        )
        if actor.position == "worker":
            assignment_scope = assignment_scope.where(ProcessingRecord.repair_no.is_(None))
        assignment_scope = assignment_scope.exists()
    conditions.append(and_(kind == "assignment", select(Assignment.no).where(
        Assignment.no == number, assignment_scope,
    ).exists()))
    repair_scope = select(Assignment.no).where(Assignment.no == Repair.assignment_no,
                                               assignment_visibility(session, actor)).exists()
    if actor.department_code == "qc":
        repair_scope = select(ProcessingRecord.no).where(
            ProcessingRecord.repair_no == Repair.no, processing_visibility(session, actor),
        ).exists()
    conditions.append(and_(kind == "repair", select(Repair.no).where(Repair.no == number, repair_scope).exists()))
    for name, model, link in (
        ("quality_assignment", QualityAssignment, select(Inspection.no).where(
            Inspection.no == QualityAssignment.inspection_no, inspection_visibility(session, actor),
        ).exists()),
        ("inspection_result", InspectionResult, select(ProcessingRecord.no).where(
            ProcessingRecord.no == InspectionResult.processing_record_no, processing_visibility(session, actor),
        ).exists()),
    ):
        conditions.append(and_(kind == name, select(model.no).where(model.no == number, link).exists()))
    conditions.append(and_(kind == "sales_shipment", select(SalesShipment.no).where(
        SalesShipment.no == number, shipment_visibility(actor),
    ).exists()))
    return or_(*conditions)


def operation_stock_visibility(session, actor):
    if actor.actor_role == "planner":
        return True
    if actor.actor_role != "production" or actor.position == "worker":
        return False
    sources = select(StockSourceBalance.source_ledger_line_id).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).join(OperationLedger, OperationLedger.no == OperationLedgerLine.ledger_no).where(
        StockSourceBalance.stock_in_operation_id == StockInOperation.id,
        StockSourceBalance.remaining_quantity > 0,
        record_visibility(session, actor, OperationLedger.record_kind, OperationLedger.record_no),
    ).exists()
    if actor.department_code != "qc":
        steps = processing_step_references()
        places = staff_labels_projection("processes")
        actual_step = select(OperationTask.id).join(steps, and_(
            steps.c.processing_route_id == OperationTask.processing_route_id,
            steps.c.step_no == StockInOperation.current_step_no,
        )).join(places, places.c.code == steps.c.process_code).where(
            OperationTask.id == StockInOperation.task_id, task_visibility(session, actor),
            places.c.workshop_code.in_(_grants(session, actor)[1]),
        ).exists()
        sources = or_(and_(StockInOperation.current_step_no.is_not(None), actual_step),
                      and_(StockInOperation.current_step_no.is_(None), sources))
    return and_(StockInOperation.department_code == actor.department_code, sources)
