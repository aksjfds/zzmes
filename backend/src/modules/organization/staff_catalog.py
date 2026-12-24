"""Worker and process catalogs scoped to authorized workshops or the outsourcing department."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from modules.errors import DomainError
from modules.organization.persistence import Group, Process, Worker, Workshop
from modules.organization.planning_catalog import process_scope

CATALOG_ENTRIES = {"workers": Worker, "processes": Process}


def _record(record, workshop, group=None):
    result = {
        "code": record.code, "name": record.name, "enabled": record.enabled,
        "workshop_code": record.workshop_code, "workshop_name": workshop.name if workshop else None,
        "department_code": record.department_code,
    }
    if group is not None:
        result.update(group_code=group.code, workshop_name=group.name)
    if isinstance(record, Worker):
        result["pay_type"] = record.pay_type
    return result


def list_rebuilt_staff(session, kind, filters, *, workshop_codes, direct=False):
    model = CATALOG_ENTRIES[kind]
    query = select(model, Workshop).outerjoin(Workshop, Workshop.code == model.workshop_code)
    if direct:
        query = query.where(model.department_code == "outsource")
    elif model is Process:
        query = query.add_columns(Group).outerjoin(Group, Group.code == Process.group_code).where(
            process_scope(Process, workshop_codes),
        )
    else:
        query = query.where(Workshop.code.in_(workshop_codes))
    if filters.code is not None:
        query = query.where(model.code == filters.code)
    if filters.workshop_code is not None:
        if model is Process and not direct and filters.workshop_code in workshop_codes:
            query = query.where(process_scope(Process, [filters.workshop_code]))
        else:
            query = query.where(model.workshop_code == filters.workshop_code)
    if filters.keyword:
        query = query.where(model.name.icontains(filters.keyword, autoescape=True))
    if filters.enabled_only:
        query = query.where(model.enabled.is_(True), direct or model.workshop_code.is_(None) | Workshop.enabled.is_(True))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(query.order_by(model.code).offset(
        (filters.page - 1) * filters.page_size,
    ).limit(filters.page_size))
    return {"data": [_record(*row) for row in rows], "total": total}


def save_rebuilt_staff(session, kind, code, payload, *, create, workshop_codes, direct=False):
    model = CATALOG_ENTRIES[kind]
    workshop = None
    if direct:
        if payload.workshop_code is not None:
            raise DomainError("staff_placement_invalid", "委外档案不能指定车间", path="workshop_code")
        department = "outsource"
    else:
        workshop = session.scalar(select(Workshop).where(
            Workshop.code == payload.workshop_code, Workshop.code.in_(workshop_codes), Workshop.enabled.is_(True),
        ).with_for_update(read=True))
        if workshop is None:
            raise DomainError("staff_workshop_denied", "无权维护此车间的工人或工艺", status_code=403)
        department = workshop.department_code
    if kind == "workers" and department == "qc" and payload.pay_type != "piece":
        raise DomainError("inspection_worker_piece_required", "质检工人必须为计件类别", path="pay_type")
    if create:
        record = model(code=code, workshop_code=payload.workshop_code, department_code=department)
        session.add(record)
    else:
        record = session.get(model, code, with_for_update=True)
        if record is None or record.department_code != department or record.workshop_code != payload.workshop_code:
            raise DomainError("staff_record_denied", "无权维护该档案", status_code=403)
    record.name, record.enabled = payload.name, payload.enabled
    if isinstance(record, Worker):
        record.pay_type = payload.pay_type
    try:
        session.flush()
    except IntegrityError as exc:
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == f"{model.__tablename__}_pkey":
            raise DomainError("staff_code_conflict", "档案编号已存在", status_code=409) from exc
        raise
    return _record(record, workshop)
