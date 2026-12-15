from modules.department_assembly.api import list_arrangement as list_assembly
from modules.department_machining.api import list_arrangement as list_machining
from modules.department_outsource.api import list_arrangement as list_outsource
from modules.department_purchase.api import list_arrangement as list_purchase
from modules.department_qc.api import list_arrangement as list_quality
from modules.department_stamp.api import list_arrangement as list_stamp
from modules.department_surface.api import list_arrangement as list_surface
from modules.department_warehouse.api import list_arrangement as list_warehouse

from database import SessionLocal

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
