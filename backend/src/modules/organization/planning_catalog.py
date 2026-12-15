from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from modules.errors import DomainError
from modules.organization.persistence import (
    Department,
    Group,
    Process,
    Worker,
    Workshop,
)


@dataclass(frozen=True, slots=True)
class WorkshopPlacement:
    department_code: str
    group_code: str | None
    workshop_code: str | None


def staff_labels_projection(kind: Literal["workers", "processes"]):
    model = Worker if kind == "workers" else Process
    return select(model.code.label("code"), model.name.label("name"), model.workshop_code).subquery()


def process_locations(session: Session, process_codes: set[str], *, active_only=True):
    statement = select(Process.code, Process.department_code, Workshop.group_code, Process.workshop_code).join(
        Workshop, Workshop.code == Process.workshop_code,
    ).where(Process.code.in_(process_codes))
    if active_only:
        statement = statement.where(Process.enabled.is_(True), Workshop.enabled.is_(True))
    return {
        code: WorkshopPlacement(department, group, workshop)
        for code, department, group, workshop in session.execute(statement)
    }


def require_scope(session, scope_kind, scope_code, department_code):
    model = {"department": Department, "group": Group, "workshop": Workshop}.get(scope_kind)
    if model is None:
        raise DomainError("processing_scope_invalid", "请选择部门、组或车间", path="scope_kind")
    row = session.get(model, scope_code, with_for_update={"read": True})
    owner = row.code if isinstance(row, Department) else getattr(row, "department_code", None)
    if row is None or owner != department_code or (isinstance(row, Workshop) and not row.enabled):
        raise DomainError("processing_scope_invalid", "内部路线范围与生产部门不一致", path="scope_code")
    return WorkshopPlacement(
        department_code, row.code if isinstance(row, Group) else getattr(row, "group_code", None),
        row.code if isinstance(row, Workshop) else None,
    )


def worker_reference(session, code, *, lock=False):
    statement = select(Worker, Workshop).join(Workshop, Workshop.code == Worker.workshop_code).where(Worker.code == code)
    if lock:
        statement = statement.with_for_update(read=True, of=(Worker, Workshop))
    row = session.execute(statement).one_or_none()
    if row is None:
        raise DomainError("worker_missing", "工人不存在", path="worker_code")
    worker, workshop = row
    return {
        "code": worker.code, "department_code": workshop.department_code,
        "workshop_code": workshop.code, "pay_type": worker.pay_type,
        "enabled": worker.enabled and workshop.enabled,
    }


def inspection_worker_choices(session):
    statement = select(Worker.code, Worker.name, Worker.workshop_code).join(
        Workshop, Workshop.code == Worker.workshop_code,
    ).where(
        Workshop.department_code == "qc", Workshop.enabled.is_(True),
        Worker.enabled.is_(True), Worker.pay_type == "piece",
    ).order_by(Worker.code)
    return [dict(row) for row in session.execute(statement).mappings()]


def require_workshop_worker(session, workshop_code, worker_code):
    worker = worker_reference(session, worker_code, lock=True)
    if not worker["enabled"] or worker["workshop_code"] != workshop_code:
        raise DomainError("workshop_worker_invalid", "请选择该车间的启用工人", path="worker_code")


def require_workshop_process(session, workshop_code, process_code):
    process = session.scalar(select(Process).join(Workshop, Workshop.code == Process.workshop_code).where(
        Process.code == process_code, Process.workshop_code == workshop_code,
        Process.enabled.is_(True), Workshop.enabled.is_(True),
    ).with_for_update(read=True, of=(Process, Workshop)))
    if process is None:
        raise DomainError("workshop_process_invalid", "请选择该车间的启用工艺", path="process_code")
