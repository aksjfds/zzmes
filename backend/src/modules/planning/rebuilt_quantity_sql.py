"""Small guarded quantity statements shared only by planning's posting writer."""

from hashlib import sha256

from domain.material_posting import MAX_QUANTITY
from sqlalchemy import BigInteger, Numeric, cast, column, func, select, update, values

from modules.errors import DomainError


def lock_keys(session, namespace, keys):
    numbers = {int.from_bytes(sha256(f"zzmes:{namespace}:{key}".encode()).digest()[:8], "big", signed=True)
               for key in keys}
    for number in sorted(numbers):
        session.execute(select(func.pg_advisory_xact_lock(cast(number, BigInteger))))


def update_quantities(session, model, primary_key, quantities, *, quantity_field="quantity", reserved_field=None):
    """Each id has (physical delta, reserved delta); partial success must abort the transaction."""
    if not quantities:
        return
    batch = values(column("row_id", BigInteger), column("quantity_delta", Numeric),
                   column("reserved_delta", Numeric)).data([
        (row_id, delta, reserved) for row_id, (delta, reserved) in sorted(quantities.items())
    ]).cte("quantity_changes")
    pk = getattr(model, primary_key)
    quantity = getattr(model, quantity_field)
    final_quantity = cast(quantity, Numeric) + batch.c.quantity_delta
    predicates = [pk == batch.c.row_id, final_quantity.between(0, MAX_QUANTITY)]
    assignments = {quantity_field: cast(final_quantity, BigInteger)}
    if reserved_field:
        final_reserved = cast(getattr(model, reserved_field), Numeric) + batch.c.reserved_delta
        predicates += [final_reserved >= 0, final_reserved <= final_quantity]
        assignments[reserved_field] = cast(final_reserved, BigInteger)
    changed = set(session.scalars(update(model).where(*predicates).values(**assignments).returning(pk)
                                 .execution_options(synchronize_session=False)))
    if changed != quantities.keys():
        raise DomainError("quantity_projection_conflict", "数量不足或投影不一致，整笔操作未完成", status_code=409)
