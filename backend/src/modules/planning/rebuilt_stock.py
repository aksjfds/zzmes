"""Resolve and lock all three physical balances before the single posting update."""

from collections import defaultdict
from dataclasses import dataclass
from json import dumps

from domain.material_posting import changed_quantity
from sqlalchemy import and_, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import (
    Stock,
    StockInOperation,
    StockInTransit,
    StockInWarehouse,
)
from modules.planning.rebuilt_quantity_sql import lock_keys, update_quantities
from modules.planning.rebuilt_stock_keys import (
    BalanceRef,
    OperationKey,
    TransitKey,
    WarehouseKey,
    dimension_values,
    location_type,
)

BALANCE_MODELS = {"operation": StockInOperation, "warehouse": StockInWarehouse, "transit": StockInTransit}
KEY_MODELS = {"operation": OperationKey, "warehouse": WarehouseKey, "transit": TransitKey}
BALANCE_CONSTRAINTS = {
    "operation": "uq_stock_in_operation_stock_id_task_id_department_code_a50884d0",
    "warehouse": "uq_stock_in_warehouse_stock_id_warehouse_code_progress_7da9beec",
    "transit": "uq_stock_in_transit_handoff_line_id",
}


@dataclass(slots=True)
class LockedBalances:
    references: dict
    rows: dict
    stock_deltas: dict


def balance_reference(row):
    for kind in ("operation", "warehouse", "transit"):
        value = getattr(row, f"stock_in_{kind}_id")
        if value is not None:
            return BalanceRef(kind, value)
    raise DomainError("stock_position_missing", "来源没有实际物料位置", status_code=409)


def _dimension_text(key):
    return dumps(dimension_values(key), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _read_references(session, refs, *, lock=False):
    rows = {}
    for kind, model in BALANCE_MODELS.items():
        ids = {ref.id for ref in refs if ref.location_type == kind}
        if not ids:
            continue
        statement = select(model).where(model.id.in_(ids)).order_by(model.id)
        if lock:
            statement = statement.with_for_update(key_share=True).execution_options(populate_existing=True)
        rows.update({BalanceRef(kind, row.id): row for row in session.scalars(statement)})
    if rows.keys() != refs:
        raise DomainError("stock_balance_missing", "物料余额不存在", status_code=409)
    return rows


def _dimension_filter(model, keys):
    fields = tuple(KEY_MODELS[location_type(keys[0])].__dataclass_fields__)
    groups = defaultdict(list)
    for key in keys:
        values = tuple(dimension_values(key).values())
        missing = tuple(index for index, value in enumerate(values) if value is None)
        groups[missing].append(tuple(value for value in values if value is not None))
    predicates = []
    for missing, values in groups.items():
        predicates.append(and_(
            tuple_(*(getattr(model, field) for index, field in enumerate(fields) if index not in missing)).in_(values),
            *(getattr(model, fields[index]).is_(None) for index in missing),
        ))
    return or_(*predicates)


def lock_posting_balances(session, materials, extra_refs):
    targets = {line.balance for line in materials} | set(extra_refs)
    refs = {target for target in targets if isinstance(target, BalanceRef)}
    for target in targets:
        if location_type(target) not in BALANCE_MODELS:
            raise DomainError("stock_location_invalid", "物料位置类型无效")
    discovered = _read_references(session, refs)
    keys = {target for target in targets if not isinstance(target, BalanceRef)}
    keys.update(KEY_MODELS[ref.location_type](**{
        name: getattr(row, name) for name in KEY_MODELS[ref.location_type].__dataclass_fields__
    }) for ref, row in discovered.items())
    stock_deltas = defaultdict(int)
    for line in materials:
        stock_id = discovered[line.balance].stock_id if isinstance(line.balance, BalanceRef) else line.balance.stock_id
        stock_deltas[stock_id] += line.quantity_delta
    net_changes = {key: value for key, value in stock_deltas.items() if value}
    if net_changes:
        stocks = list(session.scalars(select(Stock).where(Stock.id.in_(net_changes)).order_by(
            Stock.id,
        ).with_for_update(key_share=True).execution_options(populate_existing=True)))
        if {row.id for row in stocks} != net_changes.keys():
            raise DomainError("stock_missing", "物料身份不存在", status_code=409)
        for row in stocks:
            changed_quantity(row.quantity, net_changes[row.id])
    # All writers lock the same canonical dimensions, including callers supplying existing ids.
    lock_keys(session, "balance", [f"{location_type(key)}:{_dimension_text(key)}" for key in keys])
    resolved = {}
    for kind, model in BALANCE_MODELS.items():
        kind_keys = sorted((key for key in keys if location_type(key) == kind), key=_dimension_text)
        if not kind_keys:
            continue
        session.execute(insert(model).values([dimension_values(key) for key in kind_keys]).on_conflict_do_nothing(
            constraint=BALANCE_CONSTRAINTS[kind],
        ))
        rows = {KEY_MODELS[kind](**{name: getattr(row, name) for name in KEY_MODELS[kind].__dataclass_fields__}): row.id
                for row in session.scalars(select(model).where(_dimension_filter(model, kind_keys)))}
        for key in kind_keys:
            if key not in rows:
                raise DomainError("stock_dimensions_changed", "余额维度与已存在的交接记录不一致", status_code=409)
            resolved[key] = BalanceRef(kind, rows[key])
    all_refs = refs | set(resolved.values())
    locked = _read_references(session, all_refs, lock=True)
    resolved.update({ref: ref for ref in refs})
    return LockedBalances(resolved, locked, net_changes)


def apply_balance_updates(session, locked, physical, reserved):
    for kind, model in BALANCE_MODELS.items():
        updates = {}
        for ref in physical.keys() | reserved.keys():
            if ref.location_type != kind:
                continue
            delta, reservation_delta = physical.get(ref, 0), reserved.get(ref, 0)
            if delta or reservation_delta:
                updates[ref.id] = (delta, reservation_delta)
        update_quantities(session, model, "id", updates,
                          reserved_field=None if kind == "transit" else "reserved_quantity")
    update_quantities(session, Stock, "id", {key: (delta, 0) for key, delta in locked.stock_deltas.items()})
