"""Load the sole target ORM metadata without creating an engine."""

from importlib import import_module

from schema_base import Base
from sqlalchemy import MetaData

MODEL_MODULES = (
    "modules.organization.persistence",
    "modules.identity.persistence",
    "modules.sales.persistence_rebuilt",
    "modules.engineering.persistence_rebuilt",
    "modules.customer_orders.persistence_rebuilt",
    "modules.planning.persistence_rebuilt_plans",
    "modules.planning.persistence_rebuilt_execution",
    "modules.planning.persistence_rebuilt_inventory",
    "modules.planning.persistence_rebuilt_ledger",
)


def registered_schema() -> tuple[MetaData, dict[str, str]]:
    for module_name in MODEL_MODULES:
        import_module(module_name)
    owners = {
        mapper.local_table.name: mapper.class_.__module__.split(".")[1]
        for mapper in Base.registry.mappers
    }
    if set(owners) != set(Base.metadata.tables):
        raise ValueError("Target metadata contains an unmapped table")
    return Base.metadata, owners
