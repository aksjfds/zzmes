from domain.production_scope import workshop_scope
from sqlalchemy import select

from core.database import SessionLocal
from modules.organization.persistence import Department
from modules.organization.read_api import workshop_choices
from modules.organization.staff_catalog import list_rebuilt_staff, save_rebuilt_staff

__all__ = ["list_departments", "list_rebuilt_staff", "list_workshops", "save_rebuilt_staff"]


def list_departments(department_scope=None):
    statement = select(Department)
    if department_scope is not None:
        statement = statement.where(Department.code == department_scope)
    with SessionLocal() as session:
        return [{"code": row.code, "name": row.name}
                for row in session.scalars(statement.order_by(Department.code))]


def list_workshops(scope):
    with SessionLocal() as session:
        return workshop_choices(session, department_code=scope, codes=workshop_scope(scope), enabled_only=True)
