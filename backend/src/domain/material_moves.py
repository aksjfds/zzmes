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


def require_sent(row):
    if row.sent_at is None:
        raise DomainError("document_not_sent", "单据尚未发出，不能接收", status_code=409)


def handoff_state(row):
    if row.sent_at is None:
        return "unsent"
    return "confirmed" if row.received_at is not None else "pending"


def shipment_state(row):
    return "confirmed" if row.confirmed_at is not None else "pending"
