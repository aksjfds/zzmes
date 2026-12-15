"""Immutable physical balance dimensions used by the posting boundary."""

from dataclasses import asdict, dataclass
from typing import Literal

LocationType = Literal["operation", "warehouse", "transit"]


@dataclass(frozen=True, slots=True)
class BalanceRef:
    location_type: LocationType
    id: int


@dataclass(frozen=True, slots=True)
class OperationKey:
    stock_id: int
    task_id: int
    department_code: str
    current_step_no: int | None
    progress_id: int
    processing_worker_code: str | None
    inspection_worker_code: str | None
    work_status: str
    quality_status: str


@dataclass(frozen=True, slots=True)
class WarehouseKey:
    stock_id: int
    warehouse_code: str
    progress_id: int
    quality_status: str


@dataclass(frozen=True, slots=True)
class TransitKey:
    handoff_line_id: int
    stock_id: int
    source_location_type: str
    source_task_id: int | None
    source_step_no: int | None
    source_warehouse_code: str | None
    target_location_type: str
    target_task_id: int | None
    target_step_no: int | None
    target_warehouse_code: str | None
    progress_id: int
    quality_status: str


type BalanceKey = OperationKey | WarehouseKey | TransitKey
type BalanceTarget = BalanceRef | BalanceKey


def location_type(key: BalanceTarget) -> LocationType:
    if isinstance(key, BalanceRef):
        return key.location_type
    return {OperationKey: "operation", WarehouseKey: "warehouse", TransitKey: "transit"}[type(key)]


def dimension_values(key: BalanceKey) -> dict:
    return asdict(key)


def position_values(ref: BalanceRef) -> dict:
    return {f"stock_in_{ref.location_type}_id": ref.id}
