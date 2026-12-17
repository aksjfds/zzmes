from dataclasses import dataclass
from typing import Literal

from sqlalchemy import or_, select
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


def staff_labels_projection(kind: Literal["workers", "processes"], *, include_pay_type=False):
    model = Worker if kind == "workers" else Process
    query = select(model.code.label("code"), model.name.label("name"), model.workshop_code, model.department_code)
    if kind == "workers" and include_pay_type:
        query = query.add_columns(Worker.pay_type)
    return query.subquery()


def dispatch_workers_projection():
    return select(
        Worker.code, Worker.name, Worker.pay_type, Worker.enabled, Worker.workshop_code,
        Workshop.name.label("workshop_name"), Worker.department_code,
    ).outerjoin(Workshop, Workshop.code == Worker.workshop_code).where(
        or_(Worker.workshop_code.is_(None), Workshop.enabled.is_(True)),
    ).subquery()


def staff_scope(staff, department, workshops):
    if department == "outsource":
        return (staff.department_code == department) & staff.workshop_code.is_(None)
    return staff.workshop_code.in_(workshops)


def add_process_names(session, variants):
    members = [member for variant in variants for member in variant["members"]]
    if members:
        codes = {member["process_code"] for member in members}
        names = dict(session.execute(select(Process.code, Process.name).where(Process.code.in_(codes))).all())
        for member in members:
            member["process_name"] = names[member["process_code"]]


def process_locations(session: Session, process_codes: set[str], *, active_only=True):
    statement = select(Process.code, Process.department_code, Workshop.group_code, Process.workshop_code).outerjoin(
        Workshop, Workshop.code == Process.workshop_code,
    ).where(Process.code.in_(process_codes))
    if active_only:
        statement = statement.where(Process.enabled.is_(True), or_(Process.workshop_code.is_(None), Workshop.enabled.is_(True)))
    return {
        code: WorkshopPlacement(department, group, workshop)
        for code, department, group, workshop in session.execute(statement)
    }


def route_scope_labels(session, department):
    yield "department", department, session.scalar(select(Department.name).where(Department.code == department))
    groups = select(Group.code, Group.name).where(Group.department_code == department).order_by(Group.code)
    for code, name in session.execute(groups):
        yield "group", code, name


def route_processes(session, codes, *, keyword, after_code, limit):
    query = select(
        Process.code, Process.name, Process.workshop_code, Workshop.name.label("workshop_name"), Workshop.group_code,
    ).join(Workshop, Workshop.code == Process.workshop_code).where(
        Process.enabled.is_(True), Workshop.enabled.is_(True), Workshop.code.in_(codes),
    )
    if keyword:
        query = query.where(or_(*(field.icontains(keyword, autoescape=True) for field in (
            Process.code, Process.name, Workshop.name,
        ))))
    if after_code:
        query = query.where(Process.code > after_code)
    rows = session.execute(query.order_by(Process.code).limit(limit + 1)).mappings().all()
    return {"data": rows[:limit], "next_code": rows[limit - 1]["code"] if len(rows) > limit else None}


def worker_reference(session, code, *, lock=False):
    statement = select(Worker).where(Worker.code == code)
    worker = session.scalar(statement.with_for_update(read=True) if lock else statement)
    if worker is None:
        raise DomainError("worker_missing", "工人不存在", path="worker_code")
    enabled = worker.enabled
    if worker.workshop_code is not None:
        shop = select(Workshop.enabled).where(Workshop.code == worker.workshop_code)
        enabled = enabled and session.scalar(shop.with_for_update(read=True) if lock else shop)
    return {
        "code": worker.code, "department_code": worker.department_code,
        "workshop_code": worker.workshop_code, "pay_type": worker.pay_type, "enabled": enabled,
    }


def require_assignment_staff(session, department, worker, process_code):
    if not worker["enabled"] or worker["department_code"] != department:
        message = "请选择启用的加工商" if department == "outsource" else "请选择该部门的启用工人"
        raise DomainError("workshop_worker_invalid", message, path="worker_code")
    process = session.scalar(select(Process).where(
        Process.code == process_code, Process.department_code == department,
        Process.workshop_code == worker["workshop_code"], Process.enabled.is_(True),
    ).with_for_update(read=True))
    if process is None:
        raise DomainError("workshop_process_invalid", "请选择同一归属的启用工艺", path="process_code")
