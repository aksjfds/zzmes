"""Schedule dates and select a processing route on a published task."""

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, replace
from datetime import date

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from modules.engineering.node_api import permitted_nodes
from modules.errors import DomainError
from modules.planning.execution.persistence import (
    Assignment,
    OperationTask,
)
from modules.planning.plans.persistence import (
    ProductionPlan,
    ProductionPlanItem,
    StockingPlanItem,
)
from modules.planning.plans.commands import (
    PLAN_MODELS,
    Plan,
    PlanKind,
    check_plan_revision,
    lock_plan,
    require_task_plan_available,
)
from modules.planning.plans.queries import filter_task_scope, task_snapshot

type TaskKey = tuple[str | None, str]


@dataclass(frozen=True, slots=True)
class TaskSnapshot:
    id: int
    node_code: str | None
    preparation_qc_node_code: str | None
    operation_node_code: str
    department_code: str
    item_code: str
    item_kind: str
    task_quantity: int
    due_date: date | None
    process_set_id: int | None


@dataclass(frozen=True, slots=True)
class ScheduleContext:
    plan_type: PlanKind
    plan_no: str
    order_no: str | None
    plan_id: int
    item_kind: str
    product_code: str
    finishing_code: str
    version: str
    route_id: int
    quantity: int
    part_code: str | None
    first_node_code: str | None
    entry_point_code: str | None
    entry_node_code: str | None
    qc_node_code: str | None
    revision: int
    status: str
    frozen: bool
    task: TaskSnapshot
    tasks: tuple[TaskSnapshot, ...]


def _task_plan(session: Session, task_id: int, *, scope: str | None, allowed_nodes: set[str] | None):
    query = (
        select(OperationTask, ProductionPlanItem.plan_no, StockingPlanItem.plan_no)
        .select_from(OperationTask)
        .outerjoin(ProductionPlanItem, (OperationTask.plan_type == 'production') & (OperationTask.plan_id == ProductionPlanItem.id))
        .outerjoin(StockingPlanItem, (OperationTask.plan_type == 'stocking') & (OperationTask.plan_id == StockingPlanItem.id))
        .where(OperationTask.id == task_id)
    )
    row = session.execute(filter_task_scope(query, scope=scope, allowed_nodes=allowed_nodes)).one_or_none()
    if row is None:
        raise DomainError("operation_task_not_found", "工序任务不存在", status_code=404)
    task, production_no, stocking_no = row
    return task, production_no or stocking_no


def _context(plan: Plan, item, task: OperationTask, tasks: tuple[OperationTask, ...]) -> ScheduleContext:
    stocking = item if isinstance(item, StockingPlanItem) else None
    return ScheduleContext(
        plan_type=task.plan_type,
        plan_no=plan.no,
        order_no=plan.order_no if isinstance(plan, ProductionPlan) else None,
        plan_id=item.id,
        item_kind="finished" if stocking is None else stocking.item_kind,
        product_code=item.product_code,
        finishing_code=item.finishing_code,
        version=item.version,
        route_id=task.route_id,
        quantity=item.quantity,
        part_code=stocking.part_code if stocking else None,
        first_node_code=stocking.first_node_code if stocking else None,
        entry_point_code=stocking.entry_point_code if stocking else None,
        entry_node_code=stocking.entry_node_code if stocking else None,
        qc_node_code=stocking.qc_node_code if stocking else None,
        revision=plan.revision,
        status=plan.status,
        frozen=item.frozen if isinstance(item, ProductionPlanItem) else False,
        task=TaskSnapshot(**task_snapshot(task)),
        tasks=tuple(TaskSnapshot(**task_snapshot(row)) for row in tasks),
    )


def _read_context(
    session: Session, task_id: int, *, lock: bool, scope: str | None,
) -> tuple[Plan, tuple[OperationTask, ...], ScheduleContext]:
    targets = permitted_nodes(session, scope)
    candidate, plan_no = _task_plan(session, task_id, scope=scope, allowed_nodes=targets)
    kind, plan_id, route_id = candidate.plan_type, candidate.plan_id, candidate.route_id
    plan_model, item_model, _ = PLAN_MODELS[kind]
    plan = lock_plan(session, kind, plan_no) if lock else session.get(plan_model, plan_no)
    item = session.get(item_model, plan_id, populate_existing=lock)
    if plan is None or item is None or item.plan_no != plan_no:
        raise DomainError("operation_task_changed", "工序任务已变化，请刷新后重试", status_code=409)

    statement = select(OperationTask).where(
        OperationTask.plan_type == kind, OperationTask.plan_id == item.id, OperationTask.route_id == route_id, OperationTask.product_code == item.product_code,
        OperationTask.finishing_code == item.finishing_code, OperationTask.version == item.version,
    ).order_by(OperationTask.id)
    statement = filter_task_scope(statement, scope=scope, allowed_nodes=targets)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    tasks = tuple(session.scalars(statement))
    task = next((row for row in tasks if row.id == task_id), None)
    if task is None:
        raise DomainError("operation_task_changed", "工序任务已变化，请刷新后重试", status_code=409)
    return plan, tasks, _context(plan, item, task, tasks)


def read_schedule_contexts(session: Session, task_ids, *, scope=None):
    """每种计划一次读取明细、表头和同路线任务，锁定路径仍按原顺序单独复核。"""
    ids = set(task_ids)
    if not ids:
        return {}
    targets = permitted_nodes(session, scope)
    task = OperationTask
    anchors = select(task.id, task.plan_type, task.plan_id, task.route_id).where(task.id.in_(ids))
    keys = defaultdict(set)
    found_ids = set()
    for task_id, kind, plan_id, route_id in session.execute(
        filter_task_scope(anchors, scope=scope, allowed_nodes=targets)
    ):
        found_ids.add(task_id)
        keys[kind].add((plan_id, route_id))
    if found_ids != ids:
        raise DomainError("operation_task_not_found", "工序任务不存在", status_code=404)
    result = {}
    for kind, pairs in keys.items():
        plan, item, _ = PLAN_MODELS[kind]
        query = select(plan, item, task).select_from(task).join(item, task.plan_id == item.id).join(
            plan, plan.no == item.plan_no,
        ).where(
            task.plan_type == kind, tuple_(task.plan_id, task.route_id).in_(pairs),
            task.product_code == item.product_code, task.finishing_code == item.finishing_code, task.version == item.version,
        ).order_by(task.id)
        groups = defaultdict(list)
        for header, detail, row in session.execute(filter_task_scope(query, scope=scope, allowed_nodes=targets)):
            groups[header, detail, row.route_id].append(row)
        for (header, detail, _), tasks in groups.items():
            context = _context(header, detail, tasks[0], tuple(tasks))
            for snapshot in context.tasks:
                if snapshot.id in ids:
                    result[snapshot.id] = replace(context, task=snapshot)
    if result.keys() != ids:
        raise DomainError("operation_task_changed", "工序任务已变化，请刷新后重试", status_code=409)
    return result


def read_schedule_context(
    session: Session, task_id: int, *, lock: bool = False, scope: str | None = None,
) -> ScheduleContext:
    if lock:
        return _read_context(session, task_id, lock=True, scope=scope)[2]
    return read_schedule_contexts(session, [task_id], scope=scope)[task_id]


def schedule_envelope(context: ScheduleContext, tasks: Iterable[TaskSnapshot], *, revision: int | None = None) -> dict:
    return {"data": {
        "plan_type": context.plan_type,
        "plan_no": context.plan_no,
        "plan_id": context.plan_id,
        "revision": context.revision if revision is None else revision,
        "tasks": [asdict(task) for task in tasks],
    }}


def update_rebuilt_schedule(
    session: Session, task_id: int, *, expected_revision: int, due_date: date | None,
    successors: Callable[[ScheduleContext], Iterable[TaskKey]], actor_role: str,
) -> dict:
    if actor_role == "production":
        raise DomainError("schedule_access_denied", "生产账号不能修改排产", status_code=403)
    plan, tasks, context = _read_context(session, task_id, lock=True, scope=None)
    check_plan_revision(plan, expected_revision)
    require_task_plan_available(plan, frozen=context.frozen)
    source = context.task.node_code, context.task.item_code
    keys = {source} if due_date is None else {source, *successors(context)}
    by_key = {(row.node_code, row.item_code): row for row in tasks}
    if keys - by_key.keys():
        raise DomainError("schedule_tasks_changed", "后续工序任务已变化，请刷新后重试", status_code=409)
    affected = [row for row in tasks if (row.node_code, row.item_code) in keys]
    if any(row.due_date != due_date for row in affected):
        for row in affected:
            row.due_date = due_date
        plan.revision += 1
        session.flush()
    return schedule_envelope(
        context, (TaskSnapshot(**task_snapshot(row)) for row in affected), revision=plan.revision,
    )


def update_product_schedule(
    session: Session, task_id: int, *, expected_revision: int, dates: list[tuple[int, date | None]], actor_role: str,
) -> dict:
    if actor_role != "planner":
        raise DomainError("schedule_access_denied", "仅 PMC 可以修改产品排产", status_code=403)
    plan, tasks, context = _read_context(session, task_id, lock=True, scope=None)
    check_plan_revision(plan, expected_revision)
    require_task_plan_available(plan, frozen=context.frozen)
    values = dict(dates)
    if context.plan_type != "production" or len(values) != len(dates) or values.keys() != {row.id for row in tasks}:
        raise DomainError("schedule_tasks_changed", "请提交同一生产计划明细的全部任务，且不得重复", status_code=409)
    if any(row.due_date != values[row.id] for row in tasks):
        for row in tasks:
            row.due_date = values[row.id]
        plan.revision += 1
        session.flush()
    return schedule_envelope(
        context, (TaskSnapshot(**task_snapshot(row)) for row in tasks), revision=plan.revision,
    )


def process_set_locked(session: Session, task_id: int) -> bool:
    assignments = select(Assignment.no).where(Assignment.task_id == task_id)
    return bool(session.scalar(select(assignments.exists())))


def set_rebuilt_process_set(
    session: Session, task_id: int, *, expected_revision: int, process_set_id: int,
    validate_choice: Callable[[ScheduleContext], None], actor_role: str, scope: str | None,
) -> dict:
    if actor_role == "production" and scope is None:
        raise DomainError("task_scope_required", "生产账号需要指定已授权部门", status_code=403)
    plan, tasks, context = _read_context(session, task_id, lock=True, scope=scope)
    check_plan_revision(plan, expected_revision)
    require_task_plan_available(plan, frozen=context.frozen)
    task = next(row for row in tasks if row.id == task_id)
    if task.process_set_id != process_set_id:
        if process_set_locked(session, task_id):
            raise DomainError("process_set_locked", "已有派工记录，工艺路线已锁定", status_code=409)
        validate_choice(context)
        task.process_set_id = process_set_id
        plan.revision += 1
        session.flush()
    return schedule_envelope(context, (TaskSnapshot(**task_snapshot(task)),), revision=plan.revision)
