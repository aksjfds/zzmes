"""Attach the published actual-node topology to already paged planning facts."""

from collections import defaultdict
from types import SimpleNamespace

from modules.engineering.node_api import planning_nodes
from modules.engineering.rebuilt_planning_api import read_published_designs
from modules.errors import DomainError
from modules.planning import api
from modules.sales.rebuilt_customer_api import customer_names_by_codes

from application.plans_rebuilt import execution_catalog, route_for_item
from application.rebuilt_material_routing import MaterialPolicy
from database import SessionLocal


def production_board(**filters):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.production_board(session, **filters)
        names = customer_names_by_codes(session, {row["customer_code"] for row in result["data"]})
        for plan in result["data"]:
            plan["customer_name"] = names[plan.pop("customer_code")]
        return result


def _add_entries(design, tasks):
    assemblies = {node.code: node.assembly_code for node in design.nodes}
    outgoing = defaultdict(list)
    for edge in design.edges:
        outgoing[edge.source_node_code].append(edge.target_node_code)
    for (node, material), row in tasks.items():
        row["entries"] = [
            {
                "code": entry,
                "finished": design.entry_points[entry] == "OP-FINISHED",
                "downstream_task_ids": [
                    tasks[target, assemblies[target] or material]["id"] for target in outgoing[entry]
                ],
            }
            for entry in outgoing[node] if entry in design.entry_points
        ]


def annotate_progress(session, records):
    catalog = execution_catalog(planning_nodes(session))
    designs = read_published_designs(session, {(item["product_code"], item["version"], item["edition"])
                                             for plan in records for item in plan["items"]})
    for plan in records:
        for item in plan["items"]:
            key = item["product_code"], item["version"], item["edition"]
            route, _ = route_for_item(SimpleNamespace(**item), designs[key], catalog, stored=True)
            tasks = {(row["node_code"], row["item_code"]): row for row in item["tasks"]}
            if tasks.keys() != route.successors.keys():
                raise DomainError("progress_tasks_mismatch", "实际任务与本计划版号路线不一致", status_code=409)
            if plan["kind"] == "production":
                _add_entries(designs[key], tasks)
            for identity, row in tasks.items():
                if row["route_id"] != designs[key].route_id:
                    raise DomainError("progress_route_mismatch", "实际任务引用的路线已变化", status_code=409)
                row["downstream_task_ids"] = [tasks[key]["id"] for key in route.successors[identity]]
    return records


def production_progress(kind, **filters):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.list_production_progress(session, kind, **filters)
        annotate_progress(session, result["data"])
        return result


def order_progress(**filters):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.list_order_progress(session, **filters)
        names = customer_names_by_codes(session, {row["customer_code"] for row in result["data"]})
        for row in result["data"]:
            row["customer_name"] = names[row["customer_code"]]
            row["closed_at"] = row["closed_at"].isoformat() if row["closed_at"] else None
        return result


def current_materials(actor, **filters):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        policy = None

        def transfer_targets(task, stock, progress, quantity):
            nonlocal policy
            if policy is None:
                policy = MaterialPolicy(session)
            return policy.destinations(task, None, stock, progress, quantity, "internal")

        return api.list_current_materials(session, actor, transfer_targets=transfer_targets, **filters)


def stock_summary(actor, **filters):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.list_stock_summary(session, actor, **filters)
