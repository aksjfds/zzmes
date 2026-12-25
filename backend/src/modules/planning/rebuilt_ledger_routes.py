"""Original business directions for an authorized ledger page."""

from collections import defaultdict

from sqlalchemy import select

from modules.engineering.node_api import operation_nodes
from modules.organization.planning_catalog import staff_labels_projection
from modules.planning.persistence_rebuilt_execution import Assignment, Inspection, OperationTask, QualityAssignment, Repair
from modules.planning.persistence_rebuilt_inventory import MaterialRequest, SalesShipmentLine, StockInWarehouse, WarehouseBin
from modules.planning.rebuilt_handoff_queries import material_document_lines
from modules.planning.rebuilt_warehouse_transfer import transfer_routes
from modules.planning.rebuilt_manual_stock import warehouse_credit_lines
from modules.planning.rebuilt_purchase_facts import purchase_lines
from modules.planning.rebuilt_stamp_input import stamp_input_lines


def _dispatch_routes(kind):
    worker = staff_labels_projection("workers")
    if kind == "quality_assignment":
        job = QualityAssignment
        return select(job.no, Inspection.qc_node_code, worker.c.name).join_from(
            job, Inspection, Inspection.no == job.inspection_no,
        ).join(worker, worker.c.code == job.inspector_worker_code)
    job = Assignment if kind == "assignment" else Repair
    process = staff_labels_projection("processes")
    return select(job.no, OperationTask.operation_node_code, worker.c.name + " · " + process.c.name).join_from(
        job, OperationTask, OperationTask.id == job.task_id,
    ).join(worker, worker.c.code == job.worker_code).join(process, process.c.code == job.process_code)


def _routes(session, kind, numbers, nodes):
    task = OperationTask
    if kind == "material_move":
        for number, lines in material_document_lines(session, numbers).items():
            for line in lines:
                source = line["source_bin"] or nodes.get(line["result_qc"] or line["source_operation"])
                target = line["target_bin"] or nodes.get(line["target_operation"])
                yield number, source, target
    elif kind == "inspection":
        query = select(Inspection.no, task.operation_node_code, Inspection.qc_node_code).join_from(
            Inspection, task, task.id == Inspection.task_id,
        ).where(Inspection.no.in_(numbers))
        for number, source, target in session.execute(query):
            yield number, nodes[source], nodes[target]
    elif kind in {"assignment", "repair", "quality_assignment"}:
        query = _dispatch_routes(kind)
        for number, source, target in session.execute(query.where(query.selected_columns.no.in_(numbers))):
            yield number, nodes[source], target
    elif kind == "material_request":
        request = MaterialRequest
        query = select(request.no, WarehouseBin.name, task.operation_node_code).join_from(
            request, WarehouseBin, WarehouseBin.code == request.warehouse_code,
        ).join(task, task.id == request.target_task_id).where(request.no.in_(numbers))
        for number, source, target in session.execute(query):
            yield number, source, nodes[target]
    elif kind == "warehouse_transfer":
        for row in transfer_routes(session, numbers):
            yield row.ledger_no, row.source_bin, row.target_bin
    elif kind in {"purchase_receipt", "manual_stock"}:
        lines = purchase_lines() if kind == "purchase_receipt" else warehouse_credit_lines("manual_stock")
        query = select(lines.c.ledger_no, WarehouseBin.name).join_from(
            lines, WarehouseBin, WarehouseBin.code == lines.c.warehouse_code,
        ).where(lines.c.ledger_no.in_(numbers))
        for number, target in session.execute(query):
            yield number, "外购" if kind == "purchase_receipt" else "无来源", target
    elif kind == "stamp_input":
        lines = stamp_input_lines()
        query = select(lines.c.ledger_no, task.operation_node_code).join_from(
            lines, task, task.id == lines.c.task_id,
        ).where(lines.c.ledger_no.in_(numbers))
        for number, target in session.execute(query):
            yield number, "投料", nodes[target]
    elif kind == "sales_shipment":
        sale, stock = SalesShipmentLine, StockInWarehouse
        query = select(sale.shipment_no, WarehouseBin.name).join_from(
            sale, stock, stock.id == sale.stock_in_warehouse_id,
        ).join(WarehouseBin, WarehouseBin.code == stock.warehouse_code).where(sale.shipment_no.in_(numbers)).distinct()
        for number, source in session.execute(query):
            yield number, source, "客户"


def attach_routes(session, rows):
    grouped = defaultdict(set)
    for row in rows:
        grouped[row["record_kind"]].add(row["record_no"])
    nodes = {code: node["name"] for code, node in operation_nodes(session).items()}
    routes = defaultdict(set)
    for kind, numbers in grouped.items():
        for number, source, target in _routes(session, kind, numbers, nodes):
            if source and target:
                routes[kind, number].add(f"{source} → {target}")
    for row in rows:
        row["routes"] = sorted(routes[row["record_kind"], row["record_no"]])
