from modules.departments.assembly.api import list_arrangement as list_assembly
from modules.departments.machining.api import list_arrangement as list_machining
from modules.departments.outsource.api import list_arrangement as list_outsource
from modules.departments.purchase.api import list_arrangement as list_purchase
from modules.departments.qc.api import list_arrangement as list_quality
from modules.departments.stamp.api import list_arrangement as list_stamp
from modules.departments.surface.api import list_arrangement as list_surface
from modules.departments.warehouse.api import list_arrangement as list_warehouse

from core.database import SessionLocal

DEPARTMENT_ARRANGEMENTS = {
    "stamp": list_stamp,
    "machining": list_machining,
    "polishing": list_surface,
    "assembly": list_assembly,
    "qc": list_quality,
    "outsource": list_outsource,
    "purchase": list_purchase,
    "warehouse": list_warehouse,
}


def list_arrangement(department_code, filters, *, scope):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        response = DEPARTMENT_ARRANGEMENTS[department_code](session, scope=scope, **filters.model_dump())
        return response
