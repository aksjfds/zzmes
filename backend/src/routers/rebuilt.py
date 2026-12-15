from fastapi import APIRouter

from routers import (
    customer_orders,
    customers,
    department_workspace,
    materials_rebuilt,
    operations_rebuilt,
    plans_rebuilt,
    products_rebuilt,
    progress_rebuilt,
    records_rebuilt,
    reports_rebuilt,
    shipments_rebuilt,
    workshop_catalog,
    workshop_rebuilt,
)

router = APIRouter()
router.include_router(workshop_catalog.rebuilt_router)
router.include_router(products_rebuilt.rebuilt_router)
router.include_router(customers.rebuilt_router)
router.include_router(customer_orders.rebuilt_router)
router.include_router(plans_rebuilt.rebuilt_router)
router.include_router(department_workspace.rebuilt_router)
router.include_router(progress_rebuilt.rebuilt_router)
router.include_router(workshop_rebuilt.rebuilt_router)
router.include_router(materials_rebuilt.rebuilt_router)
router.include_router(shipments_rebuilt.rebuilt_router)
router.include_router(operations_rebuilt.rebuilt_router)
router.include_router(records_rebuilt.rebuilt_router)
router.include_router(reports_rebuilt.rebuilt_router)
