"""Declared warehouse/request/document boundary; direct QC handoffs use execution_api."""

from modules.planning.rebuilt_warehouse_transfer import transfer_stock
from modules.planning.rebuilt_warehouse_scope import warehouse_choices
from modules.planning.rebuilt_manual_stock import register_stock, stock_editions, stock_entry_options
from modules.planning.rebuilt_purchase import purchase_options, receive_purchase
from modules.planning.rebuilt_quality_materials import list_quality_materials
from modules.planning.rebuilt_reversal import cancel_document
from modules.planning.rebuilt_handoff_queries import list_material_documents, read_material_document
from modules.planning.rebuilt_inbound import (
    create_inbound_handoff,
    create_internal_handoff,
    create_repair_scrap_handoff,
    repair_scrap_balance,
    repair_scrap_destinations,
    internal_selection,
    result_destination_options,
)
from modules.planning.rebuilt_material_facts import (
    discover_material,
    stock_edition_keys,
)
from modules.planning.rebuilt_material_queries import (
    list_bins,
    list_request_tasks,
    list_requests,
    list_warehouse_stock,
    read_request,
    warehouse_source_options,
)
from modules.planning.rebuilt_outbound import (
    create_material_request,
    create_outbound_handoff,
    receive_handoff,
)

__all__ = [
    "warehouse_choices",
    "create_repair_scrap_handoff", "repair_scrap_balance", "repair_scrap_destinations",
    "register_stock", "transfer_stock", "stock_editions", "stock_entry_options",
    "purchase_options", "receive_purchase",
    "cancel_document", "create_inbound_handoff", "create_internal_handoff", "internal_selection", "create_material_request", "create_outbound_handoff",
    "discover_material", "list_bins", "list_material_documents", "list_request_tasks", "list_requests", "list_warehouse_stock",
    "read_material_document", "read_request", "receive_handoff", "result_destination_options", "stock_edition_keys",
    "list_quality_materials", "warehouse_source_options",
]
