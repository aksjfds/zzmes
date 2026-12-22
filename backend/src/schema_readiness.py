"""Check the deployed target schema through catalogs; never rebuild or repair it."""

import re
from functools import lru_cache

from schema_registry import registered_schema
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import dialect

# Kept in sync with database/constraint_catalog.json by the offline checker.
REQUIRED_GUARDS = (
    ("operation_reversal", "immutable_operation_reversal", "reject_fact_change", False),
    ("operation_reversal", "open_operation_reversal", "require_open_operation", False),
    ("operation_task", "task_plan_reference", "check_task_plan_reference", False),
    ("production_plan_item", "production_item_identity", "protect_plan_item_identity", False),
    ("stocking_plan_item", "stocking_item_identity", "protect_plan_item_identity", False),
    ("process_set", "processing_scope_reference", "check_processing_scope", False),
    ("department", "scope_parent_department", "protect_processing_scope_parent", False),
    ("group", "scope_parent_group", "protect_processing_scope_parent", False),
    ("worker", "worker_inspection_pay", "check_worker_inspection_pay", False),
    ("workshop", "workshop_inspection_binding", "protect_workshop_inspection_binding", False),
    ("stock_progress", "stock_progress_scope", "check_stock_progress_scope", False),
    ("stock_in_operation", "operation_stock_scope", "check_operation_stock_scope", False),
    ("assignment", "assignment_reference", "check_assignment_reference", False),
    ("repair", "repair_reference", "check_repair_reference", False),
    ("processing_record", "processing_record_reference", "check_processing_record_reference", False),
    ("stock_progress_process", "progress_process_member", "check_progress_process_member", False),
    ("inspection", "inspection_reference", "check_inspection_reference", False),
    ("quality_assignment", "quality_assignment_worker", "check_quality_assignment_worker", False),
    ("inspection_result", "inspection_result_reference", "check_inspection_result_reference", False),
    ("assignment_item", "assignment_source_reference", "check_assignment_source_reference", False),
    ("repair_source", "repair_source_reference", "check_assignment_source_reference", False),
    ("material_move_line", "move_line_reference", "check_move_line_reference", False),
    ("material_request_item", "request_item_warehouse", "check_request_item_warehouse", False),
    ("stock_in_transit", "transit_reference", "check_transit_reference", False),
    ("sales_shipment_line", "sales_stock_reference", "check_sales_stock_reference", False),
    ("stock_source_balance", "source_balance_reference", "check_source_balance_reference", False),
    ("stock_reservation", "reservation_reference", "check_reservation_reference", False),
    ("operation_ledger_line", "ledger_reservation_reference", "check_ledger_reservation_reference", False),
    ("inspection_result_output", "result_output_reference", "check_result_output_reference", True),
    ("inspection", "inspection_source_reference", "check_inspection_source_reference", True),
    ("material_move_line", "result_transfer_reference", "protect_result_transfer_reference", False),
    ("process_set_member", "process_set_members_immutable", "protect_process_set_members", False),
    ("process_set", "process_set_version_immutable", "protect_process_set_version", False),
    ("assignment", "immutable_assignment", "reject_fact_change", False),
    ("assignment_item", "immutable_assignment_item", "reject_fact_change", False),
    ("repair", "immutable_repair", "reject_fact_change", False),
    ("repair_source", "immutable_repair_source", "reject_fact_change", False),
    ("repair_item", "immutable_repair_item", "reject_fact_change", False),
    ("processing_record", "immutable_processing_record", "reject_fact_change", False),
    ("inspection", "inspection_confirmation", "protect_document_confirmation", False),
    ("quality_assignment", "immutable_quality_assignment", "reject_fact_change", False),
    ("inspection_result", "immutable_inspection_result", "reject_fact_change", False),
    ("inspection_source", "immutable_inspection_source", "reject_fact_change", False),
    ("inspection_result_output", "immutable_inspection_result_output", "reject_fact_change", False),
    ("material_request", "immutable_material_request", "reject_fact_change", False),
    ("material_request_item", "immutable_material_request_item", "reject_fact_change", False),
    ("material_move_line", "immutable_material_move_line", "reject_fact_change", False),
    ("sales_shipment_item", "immutable_sales_shipment_item", "reject_fact_change", False),
    ("sales_shipment_line", "immutable_sales_shipment_line", "reject_fact_change", False),
    ("operation_ledger", "immutable_operation_ledger", "reject_fact_change", False),
    ("operation_ledger_line", "immutable_operation_ledger_line", "reject_fact_change", False),
    ("material_stock_consumption", "immutable_material_stock_consumption", "reject_fact_change", False),
    ("purchase_order", "immutable_purchase_order", "reject_fact_change", False),
    ("purchase_receipt", "immutable_purchase_receipt", "reject_fact_change", False),
    ("stock_progress", "immutable_stock_progress", "reject_fact_change", False),
    ("stock_progress_operation", "immutable_stock_progress_operation", "reject_fact_change", False),
    ("stock_progress_process", "immutable_stock_progress_process", "reject_fact_change", False),
    ("stock", "dimensions_stock", "protect_quantity_dimensions", False),
    ("stock_in_operation", "dimensions_stock_in_operation", "protect_quantity_dimensions", False),
    ("stock_in_warehouse", "dimensions_stock_in_warehouse", "protect_quantity_dimensions", False),
    ("stock_in_transit", "dimensions_stock_in_transit", "protect_quantity_dimensions", False),
    ("stock_source_balance", "dimensions_stock_source_balance", "protect_quantity_dimensions", False),
    ("stock_progress_operation", "progress_operation_extension", "protect_progress_extension", False),
    ("stock_progress_process", "progress_process_extension", "protect_progress_extension", False),
    ("stock_reservation", "reservation_release_immutable", "protect_reservation_release", False),
    ("operation_ledger", "open_operation_header", "require_open_operation", False),
    ("operation_ledger_line", "open_operation_line", "require_open_operation", False),
    ("assignment", "open_operation_assignment", "require_open_operation", False),
    ("repair", "open_operation_repair", "require_open_operation", False),
    ("processing_record", "open_operation_processing_record", "require_open_operation", False),
    ("inspection", "open_operation_inspection", "require_open_operation", False),
    ("quality_assignment", "open_operation_quality_assignment", "require_open_operation", False),
    ("inspection_result", "open_operation_inspection_result", "require_open_operation", False),
    ("material_request", "open_operation_material_request", "require_open_operation", False),
    ("material_move", "open_operation_material_move", "require_open_operation", False),
    ("sales_shipment", "open_operation_sales_shipment", "require_open_operation", False),
    ("assignment_item", "open_operation_assignment_item", "require_open_operation", False),
    ("repair_source", "open_operation_repair_source", "require_open_operation", False),
    ("repair_item", "open_operation_repair_item", "require_open_operation", False),
    ("inspection_source", "open_operation_inspection_source", "require_open_operation", False),
    ("inspection_result_output", "open_operation_inspection_result_output", "require_open_operation", False),
    ("material_request_item", "open_operation_material_request_item", "require_open_operation", False),
    ("material_move_line", "open_operation_material_move_line", "require_open_operation", False),
    ("sales_shipment_item", "open_operation_sales_shipment_item", "require_open_operation", False),
    ("sales_shipment_line", "open_operation_sales_shipment_line", "require_open_operation", False),
    ("material_move", "document_confirmation", "protect_document_confirmation", False),
    ("sales_shipment", "shipment_milestones", "protect_shipment_milestones", False),
    ("material_stock_consumption", "consumption_references", "check_consumption_references", False),
    ("stock_reservation", "reservation_open_operation", "check_reservation_open_operation", False),
    ("operation_task", "task_identity", "protect_task_identity", False),
    ("stock_source_balance", "source_projection_history", "reject_fact_change", False),
    ("product_route", "route_identity", "protect_route_identity", False),
    ("warehouse_bin", "warehouse_custody", "protect_warehouse_custody", False),
)
REQUIRED_FUNCTIONS = (
    "assert_reversal_open",
    "check_task_plan_reference",
    "protect_plan_item_identity",
    "check_processing_scope",
    "protect_processing_scope_parent",
    "check_worker_inspection_pay",
    "protect_workshop_inspection_binding",
    "check_stock_progress_scope",
    "check_operation_stock_scope",
    "check_assignment_reference",
    "check_repair_reference",
    "check_processing_record_reference",
    "check_progress_process_member",
    "check_inspection_reference",
    "check_quality_assignment_worker",
    "check_inspection_result_reference",
    "check_assignment_source_reference",
    "check_move_line_reference",
    "check_request_item_warehouse",
    "check_transit_reference",
    "check_sales_stock_reference",
    "check_source_balance_reference",
    "check_reservation_reference",
    "check_ledger_reservation_reference",
    "check_result_output_reference",
    "check_inspection_source_reference",
    "protect_result_transfer_reference",
    "protect_process_set_members",
    "protect_process_set_version",
    "reject_fact_change",
    "protect_quantity_dimensions",
    "protect_progress_extension",
    "protect_reservation_release",
    "assert_operation_open",
    "require_open_operation",
    "protect_document_confirmation",
    "protect_shipment_milestones",
    "check_consumption_references",
    "check_reservation_open_operation",
    "protect_task_identity",
    "protect_route_identity",
    "protect_warehouse_custody",
)

COLUMNS = text("""
SELECT c.relname AS table_name, a.attname AS column_name,
       pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type, a.attnotnull AS not_null, a.attidentity AS identity_kind
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND a.attnum > 0 AND NOT a.attisdropped
""")
CONSTRAINTS = text("""
SELECT t.relname AS table_name, c.conname AS name
FROM pg_catalog.pg_constraint c
JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
WHERE n.nspname = 'public' AND c.convalidated
""")
INDEXES = text("""
SELECT t.relname AS table_name, i.relname AS name
FROM pg_catalog.pg_index p
JOIN pg_catalog.pg_class t ON t.oid = p.indrelid
JOIN pg_catalog.pg_class i ON i.oid = p.indexrelid
JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
WHERE n.nspname = 'public' AND p.indisvalid AND p.indisready
""")
GUARDS = text("""
SELECT c.relname AS table_name, t.tgname AS name, p.proname AS function_name, t.tginitdeferred AS deferred
FROM pg_catalog.pg_trigger t
JOIN pg_catalog.pg_class c ON c.oid = t.tgrelid
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
JOIN pg_catalog.pg_proc p ON p.oid = t.tgfoid
WHERE n.nspname = 'public' AND NOT t.tgisinternal AND t.tgenabled IN ('O', 'A')
""")
FUNCTIONS = text("""
SELECT p.proname AS name
FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public'
""")
ACTIVE_DOCUMENTS = {
    "assignment", "repair", "processing_record", "inspection", "quality_assignment", "inspection_result",
    "material_request", "material_move", "material_move_line", "sales_shipment", "assignment_item",
    "repair_item", "repair_source", "inspection_source", "inspection_result_output", "material_request_item",
    "sales_shipment_item", "sales_shipment_line",
}
ACTIVE_COLUMNS = text("""
SELECT c.relname, a.attname
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
WHERE n.nspname = 'mes_active' AND c.relkind = 'v' AND a.attnum > 0 AND NOT a.attisdropped
  AND (pg_catalog.pg_relation_is_updatable(c.oid, false) & 12) = 12
""")


def normalized_type(value):
    return re.sub(r"\s+", "", value).lower()


@lru_cache(maxsize=1)
def required_schema():
    metadata, _ = registered_schema()
    expected, constraints, indexes = {}, set(), set()
    pg = dialect()
    for table in metadata.tables.values():
        expected[table.name] = {
            column.name: (normalized_type(column.type.compile(dialect=pg)), not column.nullable,
                          ("a" if column.identity.always else "d") if column.identity is not None else "")
            for column in table.columns
        }
        constraints.add((table.name, table.primary_key.name or f"{table.name}_pkey"))
        constraints.update((table.name, constraint.name) for constraint in table.constraints if constraint.name)
        indexes.update((table.name, index.name) for index in table.indexes)
    return expected, constraints, indexes


def schema_ready(connection):
    views = connection.execute(text("SELECT viewname FROM pg_catalog.pg_views WHERE schemaname = 'public'"))
    if not {"user_operation_node", "user_workshop"} <= set(views.scalars()):
        return False
    expected, constraints, indexes = required_schema()
    active = {(table, column) for table, column in connection.execute(ACTIVE_COLUMNS)}
    if active != {(table, column) for table in ACTIVE_DOCUMENTS for column in expected[table]}:
        return False
    actual = {}
    for row in connection.execute(COLUMNS).mappings():
        actual.setdefault(row["table_name"], {})[row["column_name"]] = (
            normalized_type(row["data_type"]), row["not_null"], row["identity_kind"],
        )
    if set(actual) != set(expected) or any(actual.get(table) != columns for table, columns in expected.items()):
        return False
    for statement, required in ((CONSTRAINTS, constraints), (INDEXES, indexes)):
        found = {(row["table_name"], row["name"]) for row in connection.execute(statement).mappings()}
        if not required <= found:
            return False
    guards = {(row["table_name"], row["name"], row["function_name"], row["deferred"])
              for row in connection.execute(GUARDS).mappings()}
    if not {tuple(row) for row in REQUIRED_GUARDS} <= guards:
        return False
    functions = {row["name"] for row in connection.execute(FUNCTIONS).mappings()}
    return set(REQUIRED_FUNCTIONS) <= functions
