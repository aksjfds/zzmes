"""Cross-module order/configuration/task protection before planning's quantity boundary."""

from dataclasses import dataclass

from modules.customer_orders.rebuilt_order_api import lock_delivery_items
from modules.engineering.api import lock_rebuilt_product
from modules.engineering.rebuilt_planning_api import lock_processing_routes
from modules.planning.accounting_api import lock_material_documents
from modules.planning.task_state_api import lock_task_states


@dataclass(frozen=True, slots=True)
class MaterialLocks:
    tasks: dict
    documents: dict
    deliveries: object


def lock_material_subjects(
    session, tasks, *, documents=(), products=(), delivery_item_ids=(),
    allows_cleanup=False, allows_completed=False, write_task_ids=frozenset(),
):
    """Discover complete sets first; normal operations read-lock parent state."""
    references = tuple(tasks)
    deliveries = lock_delivery_items(session, delivery_item_ids) if delivery_item_ids else None
    locked = lock_task_configuration(
        session, references, products=products, allows_cleanup=allows_cleanup, allows_completed=allows_completed,
        write_task_ids=write_task_ids,
    )
    return MaterialLocks({row.id: row for row in locked}, lock_material_documents(session, documents), deliveries)


def lock_task_configuration(
    session, references, *, products=(), allows_cleanup=False, allows_completed=False, write_task_ids=frozenset(),
):
    """Protect route parents before task state; writers choose task lock strength at entry."""
    references = tuple(references)
    for product_code in sorted(set(products) | {row.product_code for row in references}):
        lock_rebuilt_product(session, product_code, shared=True)
    lock_processing_routes(session, {row.processing_route_id for row in references})
    return lock_task_states(
        session, references, allows_cleanup=allows_cleanup, allows_completed=allows_completed, write_task_ids=write_task_ids,
    )
