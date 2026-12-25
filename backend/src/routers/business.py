from fastapi import APIRouter

from routers import (
    customer_orders,
    customers,
    department_workspace,
    materials,
    operations,
    plans,
    products,
    progress,
    records,
    reports,
    shipments,
    workshop_catalog,
    workshop,
)

router = APIRouter()
router.include_router(workshop_catalog.router)
router.include_router(products.router)
router.include_router(customers.router)
router.include_router(customer_orders.router)
router.include_router(plans.router)
router.include_router(department_workspace.router)
router.include_router(progress.router)
router.include_router(workshop.router)
router.include_router(materials.router)
router.include_router(shipments.router)
router.include_router(operations.router)
router.include_router(records.router)
router.include_router(reports.router)
