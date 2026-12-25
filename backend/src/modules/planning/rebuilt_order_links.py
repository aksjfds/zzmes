from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.orm import Session

from modules.planning.persistence_rebuilt_plans import (
    ProductionPlan,
    ProductionPlanItem,
)


def list_order_plan_links(session: Session, order_numbers: Collection[str]) -> dict:
    statement = (
        select(
            ProductionPlan.order_no, ProductionPlan.no.label('plan_no'), ProductionPlan.status,
            ProductionPlan.source_plan_no,
            ProductionPlanItem.id.label("item_id"), ProductionPlanItem.order_item_id, ProductionPlanItem.frozen,
            ProductionPlanItem.product_code, ProductionPlanItem.version, ProductionPlanItem.edition,
            ProductionPlanItem.quantity,
        ).select_from(ProductionPlan)
        .join(ProductionPlanItem, ProductionPlanItem.plan_no == ProductionPlan.no)
        .where(ProductionPlan.order_no.in_(sorted(set(order_numbers))))
        .order_by(ProductionPlan.order_no, ProductionPlan.no, ProductionPlanItem.id)
    )
    return {"data": [dict(row) for row in session.execute(statement).mappings()]}
