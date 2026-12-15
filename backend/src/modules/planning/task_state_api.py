"""Shared plan-state protection for normal operations and explicitly allowed cleanup."""

from dataclasses import dataclass

from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import OperationTask
from modules.planning.rebuilt_plan_commands import (
    PLAN_MODELS,
    require_task_plan_available,
)


@dataclass(frozen=True, slots=True)
class TaskReference:
    id: int
    plan_type: str
    plan_id: int
    plan_no: str
    product_code: str
    version: str
    edition: str
    route_id: int
    node_code: str | None
    preparation_qc_node_code: str | None
    operation_node_code: str
    department_code: str
    item_kind: str
    item_code: str
    processing_route_id: int | None


def discover_task_references(session, task_ids):
    ids = set(task_ids)
    tasks = list(session.scalars(select(OperationTask).where(OperationTask.id.in_(ids)).order_by(OperationTask.id)))
    if {task.id for task in tasks} != ids:
        raise DomainError("operation_task_not_found", "工序任务不存在", status_code=404)
    parents = {}
    for kind, (_, item_model, _) in PLAN_MODELS.items():
        items = {task.plan_id for task in tasks if task.plan_type == kind}
        parents.update({(kind, item.id): item.plan_no for item in session.scalars(
            select(item_model).where(item_model.id.in_(items)),
        )})
    result = []
    for task in tasks:
        plan_no = parents.get((task.plan_type, task.plan_id))
        if plan_no is None:
            raise DomainError("operation_task_changed", "工序任务来源已变化", status_code=409)
        fields = {name: getattr(task, name) for name in TaskReference.__dataclass_fields__ if name != "plan_no"}
        result.append(TaskReference(**fields, plan_no=plan_no))
    return tuple(result)


def lock_task_states(session, references, *, allows_cleanup=False, allows_completed=False, write_task_ids=frozenset()):
    """Caller protects engineering configuration before entering this state-lock scope."""
    references = tuple(references)
    expected_ids = {row.id for row in references}
    if not set(write_task_ids) <= expected_ids:
        raise ValueError("Task write locks must belong to the discovered task set")
    plans = {}
    for kind, number in sorted({(row.plan_type, row.plan_no) for row in references}):
        plan = session.get(PLAN_MODELS[kind][0], number, with_for_update={"read": True}, populate_existing=True)
        if plan is None:
            raise DomainError("operation_task_changed", "计划来源已变化", status_code=409)
        plans[kind, number] = plan
    items = {}
    for kind, (_, model, _) in PLAN_MODELS.items():
        ids = {row.plan_id for row in references if row.plan_type == kind}
        for item in session.scalars(select(model).where(model.id.in_(ids)).order_by(model.id).with_for_update(
            read=True,
        ).execution_options(populate_existing=True)):
            items[kind, item.id] = item
    for row in references:
        item = items.get((row.plan_type, row.plan_id))
        if item is None or item.plan_no != row.plan_no:
            raise DomainError("operation_task_changed", "计划明细已变化", status_code=409)
        require_task_plan_available(
            plans[row.plan_type, row.plan_no], frozen=getattr(item, "frozen", False),
            allows_cleanup=allows_cleanup, allows_completed=allows_completed,
        )
    locked = {}
    for task_id in sorted(expected_ids):
        task = session.get(OperationTask, task_id, with_for_update={"read": task_id not in write_task_ids},
                           populate_existing=True)
        if task is not None:
            locked[task.id] = task
    for row in references:
        task = locked.get(row.id)
        if task is None or any(getattr(task, name) != getattr(row, name)
                               for name in TaskReference.__dataclass_fields__ if name != "plan_no"):
            raise DomainError("operation_task_changed", "工序任务配置已变化，请刷新后重试", status_code=409)
    return references
