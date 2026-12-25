"""Ordered SQL files for database rebuilds and schema checks."""

from pathlib import Path

DATABASE_DIR = Path(__file__).resolve().parents[2] / "database"
RESET_FILE = DATABASE_DIR / "drop_and_recreate_public_schema.sql"


def _files(directory: str, filenames: tuple[str, ...]) -> tuple[Path, ...]:
    return tuple(DATABASE_DIR / directory / filename for filename in filenames)


SCHEMA_FILES = _files("schema", (
    "01_organization.sql",
    "02_accounts.sql",
    "03_customers.sql",
    "04_engineering.sql",
    "05_orders.sql",
    "06_plans.sql",
    "07_workshop.sql",
    "08_tasks.sql",
    "09_execution.sql",
    "10_quality.sql",
    "11_inventory.sql",
    "12_handoffs.sql",
    "13_sales.sql",
    "14_ledger.sql",
    "15_constraints.sql",
    "16_triggers.sql",
    "17_views.sql",
    "18_purchasing.sql",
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
