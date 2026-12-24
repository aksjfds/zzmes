"""Authorization against concrete task nodes, workshops and inspector identities."""

from domain.operation_actor import OperationActor
from domain.permissions import require_grant
from domain.production_scope import workshop_scope
from sqlalchemy import select

from modules.engineering.node_api import covered_workshop_codes, permitted_nodes, planning_nodes
from modules.errors import DomainError
from modules.organization.planning_catalog import process_locations, worker_reference
from modules.organization.read_api import workshop_choices
from modules.planning.persistence_rebuilt_execution import (
    Inspection,
    OperationTask,
    QualityAssignment,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMoveLine,
    StockInOperation,
)


def freeze_transfer_available(*, department, plan_type, status, frozen, work_status, quality, worker, inspector):
    return (department not in {"qc", "warehouse", "purchase"} and plan_type == "production"
            and status == "published" and frozen and work_status == "idle"
            and quality in {"passed", "unclassified"} and not worker and not inspector)


def require_department_operation(actor: OperationActor, department_code, permission):
    if permission is not None:
        require_grant(actor.permissions, permission)
    if actor.actor_role != "production" or actor.department_code != department_code:
        raise DomainError("operation_department_denied", "只能由负责部门办理此操作", status_code=403)


def require_task_access(session, actor: OperationActor, task, permission, *, workshop_code=None):
    require_department_operation(actor, task.department_code, permission)
    nodes = permitted_nodes(session, actor.scope)
    if nodes is not None and task.operation_node_code not in nodes:
        raise DomainError("operation_node_denied", "无权办理此工序节点", status_code=403)
    if workshop_code is None:
        return
    target = planning_nodes(session).get(task.operation_node_code)
    allowed = workshop_scope(actor.scope)
    if (target is None or (allowed is not None and workshop_code not in allowed)
            or (target.workshop_code is not None and target.workshop_code != workshop_code)
            or not workshop_choices(session, department_code=task.department_code, group_code=target.group_code,
                                    codes=(workshop_code,), enabled_only=True)):
        raise DomainError("operation_workshop_denied", "无权办理此车间操作", status_code=403)


def require_assignment_access(session, actor: OperationActor, task, assignment, permission):
    if assignment is None or assignment.task_id != task.id:
        raise DomainError("operation_assignment_task_mismatch", "派工单不属于此工序任务", status_code=409)
    place = process_locations(session, {assignment.process_code}, active_only=False).get(assignment.process_code)
    if place is None or place.department_code != task.department_code:
        raise DomainError("assignment_process_missing", "派工单实际工艺归属不存在", status_code=409)
    workshop = place.workshop_code
    if place.group_code == "G-ASSEMBLY" and not workshop:
        workshop = worker_reference(session, assignment.worker_code)["workshop_code"]
    require_task_access(session, actor, task, permission, workshop_code=workshop)


def require_inspection_access(session, actor: OperationActor, inspection, permission):
    require_department_operation(actor, "qc", permission)
    if inspection.inspection_workshop_code not in covered_workshop_codes(session, actor.scope):
        raise DomainError("inspection_scope_denied", "无权办理此检验车间的单据", status_code=403)


def require_quality_result_access(session, actor: OperationActor, quality_assignment_no, permission):
    assignment = session.get(QualityAssignment, quality_assignment_no, with_for_update={"read": True})
    if assignment is None:
        raise DomainError("quality_assignment_missing", "派检单不存在", status_code=404)
    inspector_worker_code = assignment.inspector_worker_code
    inspection = session.get(Inspection, assignment.inspection_no)
    require_inspection_access(session, actor, inspection, permission)
    worker = worker_reference(session, inspector_worker_code, lock=True)
    if (not worker["enabled"] or worker["pay_type"] != "piece"
            or worker["workshop_code"] != inspection.inspection_workshop_code):
        raise DomainError("inspection_actor_denied", "质检工人档案不可用", status_code=403)
    return assignment, inspection


def require_handoff_access(session, actor: OperationActor, handoff, side, permission, *, selected_task=None):
    if side not in {"sender", "receiver"}:
        raise DomainError("operation_handoff_direction_invalid", "交接办理方向无效")
    department = handoff.from_department_code if side == "sender" else handoff.to_department_code
    require_department_operation(actor, department, permission)
    statement = select(OperationTask).select_from(MaterialMoveLine)
    if side == "sender":
        statement = statement.join(StockInOperation, StockInOperation.id == MaterialMoveLine.source_stock_in_operation_id)
        statement = statement.join(OperationTask, OperationTask.id == StockInOperation.task_id)
    else:
        statement = statement.join(OperationTask, OperationTask.id == MaterialMoveLine.target_task_id)
    tasks = list(session.scalars(statement.where(MaterialMoveLine.move_no == handoff.no)))
    if selected_task is not None and selected_task.id not in {task.id for task in tasks}:
        raise DomainError("operation_handoff_task_mismatch", "目标任务与交接行不一致", status_code=409)
    for task in tasks:
        require_task_access(session, actor, task, None)
