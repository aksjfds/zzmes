"""Whole-document movements and the confirmed nine-bin business directory."""

from dataclasses import replace

from modules.errors import DomainError

from domain.material_posting import require_quantity

FINISHED_WAREHOUSES = frozenset({"WH-04", "WH-05"})
SCRAP_WAREHOUSE = "WH-06"


def warehouse_purpose(code):
    return "finished" if code in FINISHED_WAREHOUSES else "scrap" if code == SCRAP_WAREHOUSE else "material"


def require_warehouse_purpose(code, purpose):
    if warehouse_purpose(code) != purpose:
        raise DomainError("warehouse_purpose_mismatch", "所选仓位不适合本次物料用途")


def require_totals(expected, actual):
    if not expected or expected.keys() != actual.keys() or any(actual[key] != value for key, value in expected.items()):
        raise DomainError("handoff_whole_document_required", "必须逐行全量办理整张单据，不能拆分或更换物料", status_code=409)
    for value in expected.values():
        require_quantity(value)


def entering_production(progress):
    return replace(progress, process_task_id=None, completed_processes=())


def handoff_state(row):
    return "received" if row.received_at is not None else "in_transit" if row.confirmed_at is not None else "pending"


def shipment_state(row):
    return "dispatched" if row.dispatched_at is not None else "confirmed" if row.confirmed_at is not None else "pending"
