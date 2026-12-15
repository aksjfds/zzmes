"""Indexed references that protect shared engineering configuration."""

from sqlalchemy import or_, select

from modules.planning.persistence_rebuilt_inventory import Stock
from modules.planning.persistence_rebuilt_plans import (
    ProductionPlan,
    ProductionPlanItem,
    StockingPlan,
    StockingPlanItem,
)


def has_protected_engineering_references(session, product_code, version=None, edition=None):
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
        if version is not None:
            query = query.where(model.version == version)
        if edition is not None:
            query = query.where(model.edition == edition)
        statements.append(query.exists())
    return bool(session.scalar(select(or_(*statements))))
