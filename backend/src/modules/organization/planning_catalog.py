from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, or_, select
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
    if kind == "processes":
        query = query.add_columns(Process.group_code)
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


def process_scope(process, workshops):
    groups = select(Workshop.group_code).where(
        Workshop.code.in_(workshops), Workshop.enabled.is_(True), Workshop.group_code.is_not(None),
    ).correlate(None)
    return or_(process.workshop_code.in_(workshops), (
        (process.department_code == "assembly") & (process.group_code == "G-ASSEMBLY")
        & process.group_code.in_(groups)
    ))


def staff_scope(staff, department, workshops):
    if department == "outsource":
        return (staff.department_code == department) & staff.workshop_code.is_(None)
    if department == "assembly" and "group_code" in staff:
        return process_scope(staff, workshops)
    return staff.workshop_code.in_(workshops)


def shared_worker_scope(department, workshops, process_code, worker_code):
    if department != "assembly":
        return True
    shared = select(Process.code).where(Process.group_code == "G-ASSEMBLY")
    return or_(process_code.not_in(shared), worker_code.in_(select(Worker.code).where(
        Worker.department_code == department, Worker.workshop_code.in_(workshops),
    )))


def add_process_names(session, variants):
    members = [member for variant in variants for member in variant["members"]]
    if members:
        codes = {member["process_code"] for member in members}
        labels = session.execute(select(
            Process.code, Process.name, func.coalesce(Group.name, Workshop.name),
        ).outerjoin(Workshop, Workshop.code == Process.workshop_code).outerjoin(
            Group, Group.code == Process.group_code,
        ).where(Process.code.in_(codes)))
        names = {code: (name, location) for code, name, location in labels}
        for member in members:
            member["process_name"], member["workshop_name"] = names[member["process_code"]]


def process_locations(session: Session, process_codes: set[str], *, active_only=True):
    statement = select(Process.code, Process.department_code, func.coalesce(Process.group_code, Workshop.group_code), Process.workshop_code).outerjoin(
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
        Process.code, Process.name, Process.workshop_code, func.coalesce(Group.name, Workshop.name).label("workshop_name"),
        func.coalesce(Process.group_code, Workshop.group_code).label("group_code"),
    ).outerjoin(Workshop, Workshop.code == Process.workshop_code).outerjoin(Group, Group.code == Process.group_code).where(
        Process.enabled.is_(True), process_scope(Process, codes),
    )
    if keyword:
        query = query.where(or_(*(field.icontains(keyword, autoescape=True) for field in (
            Process.code, Process.name, Workshop.name, Group.name,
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


def active_outsource_process(session, code):
    process = session.execute(select(Process.code, Process.name).where(
        Process.code == code, Process.department_code == "outsource", Process.enabled.is_(True),
    )).mappings().one_or_none()
    if process is None:
        raise DomainError("outsource_process_unavailable", "外发工艺缺失或已停用，请核对工程路线和工艺档案")
    return dict(process)


def require_assignment_staff(session, department, worker, process_code):
    if not worker["enabled"] or worker["department_code"] != department:
        message = "请选择启用的加工商" if department == "outsource" else "请选择该部门的启用工人"
        raise DomainError("workshop_worker_invalid", message, path="worker_code")
    process = session.scalar(select(Process).where(
        Process.code == process_code, Process.department_code == department,
        process_scope(Process, [worker["workshop_code"]]) if department == "assembly"
        else Process.workshop_code == worker["workshop_code"], Process.enabled.is_(True),
    ).with_for_update(read=True))
    if process is None:
        raise DomainError("workshop_process_invalid", "请选择同一归属的启用工艺", path="process_code")
