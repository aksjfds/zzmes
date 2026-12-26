"""Declared warehouse/request/document boundary; direct QC handoffs use execution_api."""

from modules.planning.warehouse.transfer import transfer_stock
from modules.planning.warehouse.scope import warehouse_choices
from modules.planning.warehouse.manual_stock import register_stock, stock_versions, stock_entry_options
from modules.planning.purchasing.orders import purchase_options, receive_purchase
from modules.planning.quality.materials import list_quality_materials
from modules.planning.ledger.reversal import cancel_document
from modules.planning.handoffs.queries import list_material_documents, read_material_document
from modules.planning.handoffs.inbound import (
    create_inbound_handoff,
    create_internal_handoff,
    create_repair_scrap_handoff,
    repair_scrap_balance,
    repair_scrap_destinations,
    internal_selection,
    result_destination_options,
)
from modules.planning.materials.facts import (
    discover_material,
    stock_version_keys,
)
from modules.planning.materials.queries import (
    list_bins,
    list_request_tasks,
    list_requests,
    list_warehouse_stock,
    read_request,
    warehouse_source_options,
)
from modules.planning.handoffs.outbound import (
    create_material_request,
    create_outbound_handoff,
    receive_handoff,
)

__all__ = [
    "warehouse_choices",
    "create_repair_scrap_handoff", "repair_scrap_balance", "repair_scrap_destinations",
    "register_stock", "transfer_stock", "stock_versions", "stock_entry_options",
    "purchase_options", "receive_purchase",
    "cancel_document", "create_inbound_handoff", "create_internal_handoff", "internal_selection", "create_material_request", "create_outbound_handoff",
    "discover_material", "list_bins", "list_material_documents", "list_request_tasks", "list_requests", "list_warehouse_stock",
    "read_material_document", "read_request", "receive_handoff", "result_destination_options", "stock_version_keys",
    "list_quality_materials", "warehouse_source_options",
]
