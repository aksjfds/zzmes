"""Transactions for production and stocking plan headers, lines and lifecycle."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from secrets import token_hex
from typing import Literal, Protocol

from domain.time import utc_now
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from modules.errors import DomainError
from modules.planning.execution.persistence import (
    Assignment,
    Inspection,
    OperationTask,
)
from modules.planning.materials.persistence import (
    MaterialMoveLine,
    MaterialRequest,
    PurchaseOrder,
    StockInOperation,
    StockProgress,
)
from modules.planning.plans.persistence import (
    ProductionPlan,
    ProductionPlanItem,
    StockingPlan,
    StockingPlanItem,
)

type PlanKind = Literal["production", "stocking"]
type PlanAction = Literal["publish", "withdraw", "cancel", "complete"]
type Plan = ProductionPlan | StockingPlan

PLAN_MODELS = {
    "production": (ProductionPlan, ProductionPlanItem, "P"),
    "stocking": (StockingPlan, StockingPlanItem, "B"),
}
PLAN_TRANSITIONS = {
    "publish": ("draft", "published"),
    "withdraw": ("published", "draft"),
    "cancel": ("draft", "cancelled"),
    "complete": ("published", "completed"),
}


@dataclass(frozen=True, slots=True)
class PlanItemSnapshot:
    id: int
    product_code: str
    finishing_code: str
    version: str
    quantity: int
    order_item_id: int | None = None
    frozen: bool = False
    item_kind: str | None = None
    part_code: str | None = None
    route_id: int | None = None
    first_node_code: str | None = None
    entry_point_code: str | None = None
    entry_node_code: str | None = None
    qc_node_code: str | None = None


@dataclass(frozen=True, slots=True)
class PlanSnapshot:
    kind: PlanKind
    no: str
    order_no: str | None
    status: str
    note: str
    revision: int
    created_by: int
    created_at: datetime
    published_by: int | None
    published_at: datetime | None
    completed_by: int | None
    completed_at: datetime | None
    cancelled_by: int | None
    cancelled_at: datetime | None
    items: tuple[PlanItemSnapshot, ...]


def _find_plan(session: Session, kind: PlanKind, plan_no: str, *, lock: bool = False) -> Plan:
    model = PLAN_MODELS[kind][0]
    plan = session.get(model, plan_no, with_for_update=lock, populate_existing=lock)
    if plan is None:
        raise DomainError("plan_not_found", "计划不存在", status_code=404)
    return plan


def lock_plan(session: Session, kind: PlanKind, plan_no: str) -> Plan:
    return _find_plan(session, kind, plan_no, lock=True)


def check_plan_revision(plan: Plan | PlanSnapshot, expected_revision: int) -> None:
    if plan.revision != expected_revision:
        raise DomainError("plan_revision_conflict", "计划已更新，请刷新后重试", status_code=409)


class TaskPlanState(Protocol):
    @property
    def status(self) -> str: ...


def require_task_plan_available(
    plan: TaskPlanState, *, frozen: bool, allows_cleanup: bool = False,
) -> None:
    if plan.status == "published" and (allows_cleanup or not frozen):
        return
    if plan.status == "completed" and allows_cleanup:
        return
    if frozen and plan.status == "published":
        raise DomainError("plan_item_frozen", "计划明细已冻结", status_code=409)
    raise DomainError("task_plan_unavailable", "当前计划状态不允许办理该工序操作", status_code=409)


def _item_snapshot(row: ProductionPlanItem | StockingPlanItem) -> PlanItemSnapshot:
    common = {
        "id": row.id, "product_code": row.product_code, "finishing_code": row.finishing_code, "version": row.version,
        "quantity": row.quantity,
    }
    if isinstance(row, ProductionPlanItem):
        return PlanItemSnapshot(**common, order_item_id=row.order_item_id, frozen=row.frozen)
    return PlanItemSnapshot(
        **common, item_kind=row.item_kind, part_code=row.part_code, route_id=row.route_id, first_node_code=row.first_node_code,
        entry_point_code=row.entry_point_code, entry_node_code=row.entry_node_code, qc_node_code=row.qc_node_code,
    )


def _snapshot(session: Session, kind: PlanKind, plan: Plan) -> PlanSnapshot:
    item = PLAN_MODELS[kind][1]
    rows = session.scalars(
        select(item).where(item.plan_no == plan.no).order_by(item.id).execution_options(populate_existing=True)
    )
    return PlanSnapshot(
        kind=kind, no=plan.no, order_no=plan.order_no if isinstance(plan, ProductionPlan) else None,
        status=plan.status, note=plan.note, revision=plan.revision, created_by=plan.created_by, created_at=plan.created_at,
        published_by=plan.published_by, published_at=plan.published_at, completed_by=plan.completed_by,
        completed_at=plan.completed_at, cancelled_by=plan.cancelled_by, cancelled_at=plan.cancelled_at,
        items=tuple(_item_snapshot(row) for row in rows),
    )


def get_plan_snapshot(session: Session, kind: PlanKind, plan_no: str, *, lock: bool = False) -> PlanSnapshot:
    return _snapshot(session, kind, _find_plan(session, kind, plan_no, lock=lock))


def _new_header(
    session: Session, kind: PlanKind, requested: str | None, order_no: str | None, note: str, actor_id: int,
    source_plan_no: str | None,
) -> Plan:
    model, _, prefix = PLAN_MODELS[kind]
    number = (requested or "").strip()
    values = {"note": note, "created_by": actor_id}
    if kind == "production":
        if not order_no:
            raise DomainError("plan_order_required", "生产计划必须关联客户订单", path="order_no")
        values["order_no"] = order_no
        values["source_plan_no"] = source_plan_no
    elif order_no is not None:
        raise DomainError("stocking_order_forbidden", "备料计划不能关联客户订单", path="order_no")
    for _ in range(1 if number else 8):
        plan = session.scalar(
            insert(model).values(no=number or f"{prefix}-{token_hex(4).upper()}", **values)
            .on_conflict_do_nothing(index_elements=[model.no])
            .returning(model)
        )
        if plan is not None:
            return plan
    if number:
        raise DomainError("plan_number_exists", "该计划号已存在", status_code=409, path="plan_no")
    raise DomainError("plan_number_conflict", "暂时无法生成计划号，请重试", status_code=409)


def _check_plan_item_keys(kind: PlanKind, items: Sequence[dict]) -> None:
    if not items:
        raise DomainError("plan_items_required", "计划必须至少填写一条明细", path="items")
    product_fields = ("product_code", "finishing_code", "version")
    key_fields = (*product_fields, "order_item_id" if kind == "production" else "part_code")
    keys = {tuple(item.get(field) for field in key_fields) for item in items}
    if len(keys) != len(items):
        raise DomainError("duplicate_plan_item", "计划明细有重复的生产对象", path="items")


def _check_source(session: Session, order_no: str | None, source_no: str | None, items: Sequence[dict]) -> None:
    ids = [item.get("source_plan_item_id") for item in items]
    if source_no is None:
        if any(identity is not None for identity in ids):
            raise DomainError("plan_source_required", "请从原生产计划发起补料", path="items")
        return
    if None in ids or len(set(ids)) != len(ids):
        raise DomainError("plan_source_items_invalid", "请选择来源计划明细，同一明细只能选择一次", path="items")
    source = lock_plan(session, "production", source_no)
    if source.source_plan_no is not None or source.status not in ("published", "completed"):
        raise DomainError("plan_source_invalid", "请选择已发布或已完成的普通生产计划", status_code=409)
    if source.order_no != order_no:
        raise DomainError("plan_source_order_mismatch", "补料计划须使用原计划的客户订单", path="order_no")
    model = ProductionPlanItem
    originals = {row.id: row for row in session.scalars(select(model).where(
        model.plan_no == source.no, model.id.in_(ids),
    ))}
    for index, item in enumerate(items):
        original = originals.get(item["source_plan_item_id"])
        if original is None or any(item[key] != getattr(original, key)
                                   for key in ("order_item_id", "product_code", "finishing_code", "version")):
            raise DomainError("plan_source_mismatch", f"第 {index + 1} 行与原计划明细不符，请重新选择", path="items")


def _insert_items(session: Session, kind: PlanKind, plan: Plan, items: Sequence[dict]) -> None:
    model = PLAN_MODELS[kind][1]
    owner = {"plan_no": plan.no}
    if isinstance(plan, ProductionPlan):
        owner["order_no"] = plan.order_no
    session.add_all(model(**owner, **item) for item in items)


def create_rebuilt_plan(
    session: Session, kind: PlanKind, *, plan_no: str | None, order_no: str | None, note: str,
    items: Sequence[dict], actor_id: int, source_plan_no: str | None = None,
) -> PlanSnapshot:
    _check_plan_item_keys(kind, items)
    if kind == "production":
        _check_source(session, order_no, source_plan_no, items)
    plan = _new_header(session, kind, plan_no, order_no, note, actor_id, source_plan_no)
    _insert_items(session, kind, plan, items)
    session.flush()
    return _snapshot(session, kind, plan)


def edit_rebuilt_plan(
    session: Session, kind: PlanKind, plan_no: str, *, expected_revision: int, note: str, items: Sequence[dict],
) -> PlanSnapshot:
    plan = lock_plan(session, kind, plan_no)
    check_plan_revision(plan, expected_revision)
    if plan.status != "draft":
        raise DomainError("plan_edit_requires_draft", "只有草稿计划可以编辑", status_code=409)
    _check_plan_item_keys(kind, items)
    if isinstance(plan, ProductionPlan):
        _check_source(session, plan.order_no, plan.source_plan_no, items)
    model = PLAN_MODELS[kind][1]
    session.execute(delete(model).where(model.plan_no == plan_no))
    _insert_items(session, kind, plan, items)
    plan.note = note
    plan.revision += 1
    session.flush()
    return _snapshot(session, kind, plan)


def _plan_tasks(kind: PlanKind, plan_no: str):
    item = PLAN_MODELS[kind][1]
    return (OperationTask.plan_type == kind) & OperationTask.plan_id.in_(
        select(item.id).where(item.plan_no == plan_no),
    )


def _has_material_history(session: Session, kind: PlanKind, plan_no: str) -> bool:
    task_ids = select(OperationTask.id).where(_plan_tasks(kind, plan_no))
    references = (
        PurchaseOrder.task_id, Assignment.task_id, Inspection.qc_task_id, StockInOperation.task_id,
        StockProgress.process_task_id,
        MaterialRequest.target_task_id, MaterialMoveLine.target_task_id,
    )
    return bool(session.scalar(select(or_(*(
        select(column).where(column.in_(task_ids)).exists() for column in references
    )))))


def _withdraw(session: Session, kind: PlanKind, plan: Plan) -> None:
    if kind == "production" and session.scalar(select(ProductionPlan.no).where(
        ProductionPlan.source_plan_no == plan.no,
    ).limit(1)) is not None:
        raise DomainError("plan_has_supplements", "已有补料计划引用原明细，不能撤回发布", status_code=409)
    if _has_material_history(session, kind, plan.no):
        raise DomainError("plan_material_history", "计划已有物料操作，不能撤回发布", status_code=409)
    if kind == "production" and session.scalar(select(ProductionPlanItem.id).where(
        ProductionPlanItem.plan_no == plan.no, ProductionPlanItem.frozen.is_(True),
    ).limit(1)) is not None:
        raise DomainError("plan_items_frozen", "请先解冻计划明细，再撤回发布", status_code=409)
    session.execute(delete(OperationTask).where(_plan_tasks(kind, plan.no)))
    plan.published_at = None
    plan.published_by = None


def _publish(session: Session, kind: PlanKind, plan: Plan, tasks: Sequence[dict], actor_id: int, now: datetime) -> None:
    item = PLAN_MODELS[kind][1]
    statement = select(item.id, item.product_code, item.finishing_code, item.version).where(item.plan_no == plan.no)
    planned_items = {item_id: (product, finishing_code, version) for item_id, product, finishing_code, version in session.execute(statement)}
    item_ids = set()
    for task in tasks:
        item_id = task.get("plan_id")
        item_ids.add(item_id)
        if (task.get("plan_type") != kind
                or planned_items.get(item_id) != (task.get("product_code"), task.get("finishing_code"), task.get("version"))):
            raise DomainError("plan_task_item_invalid", "工序任务与当前计划明细不一致", path="items")
    if not planned_items or item_ids != planned_items.keys():
        raise DomainError("plan_tasks_missing", "计划明细缺少有效工序任务", path="items")
    session.add_all(OperationTask(**task) for task in tasks)
    plan.published_by = actor_id
    plan.published_at = now


def change_rebuilt_plan_status(
    session: Session, kind: PlanKind, plan_no: str, *, expected_revision: int, action: PlanAction, actor_id: int,
    tasks: Sequence[dict] = (),
) -> PlanSnapshot:
    plan = lock_plan(session, kind, plan_no)
    check_plan_revision(plan, expected_revision)
    source, target = PLAN_TRANSITIONS[action]
    if plan.status != source:
        raise DomainError("invalid_plan_status", "当前计划状态不允许此操作", status_code=409)
    now = max(utc_now(), plan.published_at or plan.created_at)
    if action == "publish":
        _publish(session, kind, plan, tasks, actor_id, now)
    elif action == "withdraw":
        _withdraw(session, kind, plan)
    elif action == "cancel":
        plan.cancelled_by = actor_id
        plan.cancelled_at = now
    else:
        plan.completed_by = actor_id
        plan.completed_at = now
    plan.status = target
    plan.revision += 1
    session.flush()
    return _snapshot(session, kind, plan)


def set_rebuilt_plan_freeze(
    session: Session, plan_no: str, item_id: int, *, expected_revision: int, frozen: bool,
) -> PlanSnapshot:
    plan = lock_plan(session, "production", plan_no)
    check_plan_revision(plan, expected_revision)
    require_task_plan_available(plan, frozen=False)
    item = session.scalar(
        select(ProductionPlanItem)
        .where(ProductionPlanItem.plan_no == plan_no, ProductionPlanItem.id == item_id)
        .execution_options(populate_existing=True)
    )
    if item is None:
        raise DomainError("plan_item_not_found", "生产计划明细不存在", status_code=404)
    if item.frozen != frozen:
        item.frozen = frozen
        plan.revision += 1
        session.flush()
    return _snapshot(session, "production", plan)
