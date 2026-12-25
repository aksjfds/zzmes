"""Ordered SQL files for database rebuilds and schema checks."""

from pathlib import Path

DATABASE_DIR = Path(__file__).resolve().parents[1] / "database"
RESET_FILE = DATABASE_DIR / "drop_and_recreate_public_schema.sql"


def _files(directory: str, filenames: tuple[str, ...]) -> tuple[Path, ...]:
    return tuple(DATABASE_DIR / directory / filename for filename in filenames)


SCHEMA_FILES = _files("schema", (
    "01_departments_accounts_and_sessions.sql",
    "02_customers.sql",
    "03_products_versions_bom_and_routes.sql",
    "04_customer_orders.sql",
    "05_production_and_stocking_plans.sql",
    "06_workers_and_internal_routes.sql",
    "07_operation_tasks_and_assignments.sql",
    "08_quality_inspections.sql",
    "09_warehouse_and_department_stock.sql",
    "10_material_moves_and_sales.sql",
    "11_operation_ledger.sql",
    "12_cross_table_references.sql",
    "13_reference_integrity.sql",
    "14_immutable_facts.sql",
    "15_active_business_views.sql",
    "16_purchase_receipts.sql",
))

BASE_DATA_FILES = _files("seed/base", (
    "01_production_departments.sql",
    "02_development_accounts.sql",
    "03_warehouse_bins.sql",
    "04_outsource_processes.sql",
))

DEMO_DATA_FILES = _files("seed/demo", (
    "01_grinding_and_qc_catalogs.sql",
    "02_sample_customers.sql",
    "03_engineering_products.sql",
    "04_customer_orders.sql",
    "05_production_plans.sql",
    "06_creation_ledger.sql",
))
