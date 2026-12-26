"""Indexed references that protect shared engineering configuration."""

from sqlalchemy import or_, select

from modules.planning.materials.persistence import Stock
from modules.planning.execution.persistence import OperationTask
from modules.planning.plans.persistence import (
    ProductionPlan,
    ProductionPlanItem,
    StockingPlan,
    StockingPlanItem,
)


def task_process_sets():
    return select(OperationTask.process_set_id).where(OperationTask.process_set_id.is_not(None))


def process_set_in_use(session, set_id):
    return session.scalar(select(task_process_sets().where(OperationTask.process_set_id == set_id).exists()))


def has_protected_engineering_references(session, product_code, finishing_code=None, version=None):
    production = select(ProductionPlanItem.id).join(
        ProductionPlan, ProductionPlan.no == ProductionPlanItem.plan_no,
    ).where(ProductionPlan.status.in_(("published", "completed")))
    stocking = select(StockingPlanItem.id).join(
        StockingPlan, StockingPlan.no == StockingPlanItem.plan_no,
    ).where(StockingPlan.status.in_(("published", "completed")))
    # Even a zero historical stock row retains immutable material/progress references.
    statements = []
    for query, model in ((production, ProductionPlanItem), (stocking, StockingPlanItem), (select(Stock.id), Stock)):
        query = query.where(model.product_code == product_code)
        if finishing_code is not None:
            query = query.where(model.finishing_code == finishing_code)
        if version is not None:
            query = query.where(model.version == version)
        statements.append(query.exists())
    return bool(session.scalar(select(or_(*statements))))
