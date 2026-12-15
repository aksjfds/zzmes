from modules.customer_orders.descriptor import MODULE as CUSTOMER_ORDERS
from modules.department_assembly.descriptor import MODULE as DEPARTMENT_ASSEMBLY
from modules.department_machining.descriptor import MODULE as DEPARTMENT_MACHINING
from modules.department_outsource.descriptor import MODULE as DEPARTMENT_OUTSOURCE
from modules.department_purchase.descriptor import MODULE as DEPARTMENT_PURCHASE
from modules.department_qc.descriptor import MODULE as DEPARTMENT_QC
from modules.department_stamp.descriptor import MODULE as DEPARTMENT_STAMP
from modules.department_surface.descriptor import MODULE as DEPARTMENT_SURFACE
from modules.department_warehouse.descriptor import MODULE as DEPARTMENT_WAREHOUSE
from modules.engineering.descriptor import MODULE as ENGINEERING
from modules.identity.descriptor import MODULE as IDENTITY
from modules.organization.descriptor import MODULE as ORGANIZATION
from modules.planning.descriptor import MODULE as PLANNING
from modules.sales.descriptor import MODULE as SALES

MODULES = {
    module.name: module
    for module in (
        IDENTITY,
        ORGANIZATION,
        ENGINEERING,
        SALES,
        CUSTOMER_ORDERS,
        PLANNING,
        DEPARTMENT_STAMP,
        DEPARTMENT_MACHINING,
        DEPARTMENT_SURFACE,
        DEPARTMENT_OUTSOURCE,
        DEPARTMENT_PURCHASE,
        DEPARTMENT_ASSEMBLY,
        DEPARTMENT_QC,
        DEPARTMENT_WAREHOUSE,
    )
}


def module_descriptor(name: str):
    try:
        return MODULES[name]
    except KeyError as exc:
        raise LookupError(f"Unknown business module: {name}") from exc


def module_manifests() -> list[dict]:
    return [
        {
            "name": module.name,
            "api_version": module.api_version,
            "public_api": module.public_api,
            "collaboration_apis": list(module.collaboration_apis),
            "owns": list(module.owns),
            "collaborates_with": list(module.collaborates_with),
        }
        for module in MODULES.values()
    ]
