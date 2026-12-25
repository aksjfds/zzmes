"""Direct warehouse registration against a published design, without plan output."""

from sqlalchemy import select

from domain import permissions as p
from domain.material_moves import warehouse_purpose
from domain.material_posting import MaterialLine, PostingBatch
from domain.material_routes import compile_material_routes
from modules.engineering.rebuilt_planning_api import (
    material_labels_projection, read_material_entries, read_published_design, search_published_editions,
)
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_inventory import StockInWarehouse, WarehouseBin
from modules.planning.persistence_rebuilt_ledger import OperationLedger, OperationLedgerLine
from modules.planning.rebuilt_material_facts import require_warehouse_access
from modules.planning.rebuilt_operation_access import require_department_operation
from modules.planning.rebuilt_stock_keys import WarehouseKey
from modules.planning.rebuilt_stock_progress import (
    ProgressSpec, StockIdentity, ensure_stock_identities, reuse_stock_progress,
)


def warehouse_credit_lines(*kinds):
    line, balance = OperationLedgerLine, StockInWarehouse
    return select(
        OperationLedger.action_kind, line.ledger_no, balance.stock_id, balance.warehouse_code, line.quantity_delta,
    ).join_from(line, balance, balance.id == line.stock_in_warehouse_id).join(
        OperationLedger, OperationLedger.no == line.ledger_no,
    ).where(OperationLedger.action_kind.in_(kinds), line.quantity_delta > 0).subquery()


def manual_stock_bin(session, number):
    lines = warehouse_credit_lines("manual_stock")
    return session.execute(select(WarehouseBin).join_from(
        WarehouseBin, lines, lines.c.warehouse_code == WarehouseBin.code,
    ).where(lines.c.ledger_no == number)).scalar_one()


def stock_editions(session, actor, keyword):
    require_department_operation(actor, "warehouse", p.WAREHOUSE_MANUAL)
    return search_published_editions(session, keyword, 50)


def _choices(session, actor, payload, catalog):
    require_department_operation(actor, "warehouse", p.WAREHOUSE_MANUAL)
    require_warehouse_access(session, actor, payload.warehouse_code, p.WAREHOUSE_MANUAL)
    purpose = warehouse_purpose(payload.warehouse_code)
    key = payload.product_code, payload.version, payload.edition
    design = read_published_design(session, key)
    routes = compile_material_routes(design, catalog)
    entries = read_material_entries(session, key)
    labels = material_labels_projection().c
    names = dict(session.execute(select(labels.item_code, labels.item_name).where(
        labels.product_code == payload.product_code, labels.version == payload.version,
    )).all())
    def node_option(code):
        return {"node_code": code, "operation_node_code": routes.nodes[code].operation_node_code}

    choices = []
    for item, kind in sorted(design.material_kinds.items()):
        if purpose == "scrap":
            candidates = [None]
        elif purpose == "finished" and kind == "finished":
            candidates = [entry for entry in entries.values() if entry.entry_kind == "finished"]
        elif purpose == "material" and kind in {"part", "assembly"}:
            candidates = [entry for entry in entries.values() if entry.entry_kind == "warehouse"
                          and (entry.node_code, item) in routes.outgoing]
        else:
            continue
        for entry in candidates:
            routes.validate_manual_entry(entry, item, purpose)
            request_nodes = []
            if purpose == "material":
                targets = routes.eligible_stock_tasks(entry, item)
                request_nodes = [node_option(node) for node, _ in sorted(targets)
                                 if routes.nodes[node].operation_node_code not in {"OP-BUY", None}]
                if not request_nodes:
                    continue
            processing = routes.manual_processing_nodes(entry, item)
            choices.append({"item_code": item, "item_name": names[item],
                            "operations": sorted({node["operation_node_code"] for node in request_nodes}),
                            "request_nodes": request_nodes,
                            "processing_nodes": [node_option(node) for node in processing],
                            "entry_point_code": entry.node_code if entry else None})
    return design, choices


def stock_entry_options(session, actor, payload, catalog):
    return _choices(session, actor, payload, catalog)[1]


def register_stock(session, journal, actor, payload, catalog):
    design, choices = _choices(session, actor, payload, catalog)
    entry = payload.entry_point_code
    choice = next((row for row in choices if row["item_code"] == payload.item_code
                   and row["entry_point_code"] == entry), None)
    if choice is None:
        raise DomainError("manual_stock_invalid", "仓位、物料或入库位置不匹配，请重新选择", status_code=409)
    selected = set(payload.completed_operations)
    allowed = {node["node_code"] for node in choice["processing_nodes"]}
    if len(selected) != len(payload.completed_operations) or not selected <= allowed:
        raise DomainError("manual_stock_operations_invalid", "已加工工序与物料或入库位置不符，请重新选择")
    if design.entry_points.get(entry) == "OP-BUY":
        selected.add(entry)
    identity = StockIdentity(payload.product_code, payload.version, payload.edition, payload.item_code)
    stock = ensure_stock_identities(session, [identity])[identity]
    spec = ProgressSpec(stock, design.route_id, entry_point_code=entry, entry_node_code=entry,
                        completed_operations=tuple(sorted(selected)))
    progress = reuse_stock_progress(session, [spec])[spec]
    quality = "scrap" if warehouse_purpose(payload.warehouse_code) == "scrap" else "passed"
    balance = WarehouseKey(stock, payload.warehouse_code, progress, quality)
    journal.record("manual_stock", journal.no, receipt_note=(payload.note or "").strip() or None)
    journal.post(PostingBatch(materials=(MaterialLine(balance, payload.quantity),)))
    return {"data": {"record_kind": "manual_stock", "record_no": journal.no,
                     "quantity": payload.quantity, "state": "confirmed"}}
