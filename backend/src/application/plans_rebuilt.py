from dataclasses import asdict

from domain.plan_routes import (
    OperationDefinition,
    derive_full_plan,
    derive_part_plan,
    preparation_choices,
)
from domain.production_operations import QC_NODES
from modules.customer_orders.rebuilt_order_api import lock_open_order, lock_order_items
from modules.engineering.api import lock_rebuilt_product
from modules.engineering.node_api import planning_nodes
from modules.engineering.rebuilt_planning_api import (
    assembly_defaults,
    read_published_design,
    read_published_designs,
)
from modules.errors import DomainError
from modules.planning import plan_api as api
from schemas.rebuilt_plans import PlanEnvelope

from application.rebuilt_operations import execute_operation
from database import SessionLocal


def _edition_key(item):
    return item.product_code, item.version, item.edition


def _designs(session, items):
    keys = {_edition_key(item) for item in items}
    for product_code in sorted({key[0] for key in keys}):
        lock_rebuilt_product(session, product_code, shared=True)
    return read_published_designs(session, keys)


def execution_catalog(rows):
    return {code: OperationDefinition(code, location.department_code) for code, location in rows.items()}


def _lock_order(session, order_no, items):
    if order_no is not None:
        lock_open_order(session, order_no, purpose="plan")
        lock_order_items(session, order_no, [item.order_item_id for item in items])


def _require_draft(plan):
    if plan.status != "draft":
        raise DomainError("plan_not_draft", "只有草稿计划可以编辑或发布", status_code=409)


def route_for_item(item, design, targets, *, stored):
    if getattr(item, "item_kind", None) != "part":
        return derive_full_plan(design, item.quantity, targets), None
    preparation = derive_part_plan(
        design, item.part_code, item.first_node_code, item.quantity, item.qc_node_code, targets,
        entry_node_code=item.entry_node_code,
    )
    return preparation.route, preparation


def _item_data(session, items, *, designs, kind):
    targets = execution_catalog(planning_nodes(session, lock=True))
    records = []
    for item in items:
        design = designs[_edition_key(item)]
        _, preparation = route_for_item(item, design, targets, stored=False)
        values = item.model_dump()
        if kind == "stocking":
            values["route_id"] = design.route_id
        if preparation is not None:
            values.update(
                entry_node_code=preparation.entry_node_code, qc_node_code=preparation.qc_node_code,
                entry_point_code=preparation.entry_node_code or f"preparation:{item.first_node_code}",
            )
        records.append(values)
    return records


def _publish_tasks(session, kind, plan, designs):
    targets = execution_catalog(planning_nodes(session, lock=True))
    tasks = []
    assembly = {True: [], False: []}
    for item in plan.items:
        key = _edition_key(item)
        design = designs[key]
        route, preparation = route_for_item(item, design, targets, stored=True)
        if preparation is not None:
            actual = preparation.entry_node_code or f"preparation:{item.first_node_code}"
            if actual != item.entry_point_code or design.route_id != item.route_id:
                raise DomainError("preparation_entry_changed", "备料入库归组已变化，请重新编辑计划", status_code=409)
        for task in route.tasks:
            row = {
                "plan_type": kind, "plan_id": item.id, "product_code": key[0], "version": key[1], "edition": key[2],
                "route_id": design.route_id, **asdict(task),
            }
            tasks.append(row)
            if task.operation_node_code == "OP-ASSEMBLY":
                assembly[task.key in route.main_inspection_tasks].append(row)
    for main_qc, rows in assembly.items():
        defaults = assembly_defaults(session, {row["product_code"] for row in rows}, main_qc=main_qc)
        for row in rows:
            row["process_set_id"] = defaults[row["product_code"]]
    return tasks


def list_plans(kind, **filters):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.list_rebuilt_plans(session, kind, **filters)


def get_plan(kind, plan_no):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.get_rebuilt_plan(session, kind, plan_no)


def list_order_plan_links(order_numbers):
    with SessionLocal() as session:
        return api.list_order_plan_links(session, order_numbers)


def create_plan(kind, payload, *, request_id, actor):
    order_no = getattr(payload, "order_no", None)

    def perform(session, journal):
        _lock_order(session, order_no, payload.items)
        designs = _designs(session, payload.items)
        plan = api.create_rebuilt_plan(
            session, kind, plan_no=payload.no or None, order_no=order_no, note=payload.note,
            source_plan_no=getattr(payload, "source_plan_no", None),
            items=_item_data(session, payload.items, designs=designs, kind=kind), actor_id=actor.actor_id,
        )
        journal.record(f"{kind}_plan", plan.no)
        return api.get_rebuilt_plan(session, kind, plan.no)

    return execute_operation(request_id, actor, "plan_create", payload, PlanEnvelope, perform, kind=kind)


def edit_plan(kind, plan_no, payload, *, request_id, actor):
    def perform(session, journal):
        original = api.get_plan_snapshot(session, kind, plan_no)
        api.check_plan_revision(original, payload.expected_revision)
        _require_draft(original)
        _lock_order(session, original.order_no, payload.items)
        designs = _designs(session, payload.items)
        item_data = _item_data(session, payload.items, designs=designs, kind=kind)
        locked = api.get_plan_snapshot(session, kind, plan_no, lock=True)
        api.check_plan_revision(locked, payload.expected_revision)
        _require_draft(locked)
        api.edit_rebuilt_plan(
            session, kind, plan_no, expected_revision=payload.expected_revision, note=payload.note,
            items=item_data,
        )
        journal.record(f"{kind}_plan", plan_no)
        return api.get_rebuilt_plan(session, kind, plan_no)

    return execute_operation(request_id, actor, "plan_edit", payload, PlanEnvelope, perform, kind=kind, plan_no=plan_no)


def change_status(kind, plan_no, payload, *, request_id, actor):
    def perform(session, journal):
        tasks = ()
        if payload.action == "publish":
            original = api.get_plan_snapshot(session, kind, plan_no)
            api.check_plan_revision(original, payload.expected_revision)
            _require_draft(original)
            _lock_order(session, original.order_no, original.items)
            designs = _designs(session, original.items)
            planning_nodes(session, lock=True)
            locked = api.get_plan_snapshot(session, kind, plan_no, lock=True)
            api.check_plan_revision(locked, payload.expected_revision)
            _require_draft(locked)
            tasks = _publish_tasks(session, kind, locked, designs)
        api.change_rebuilt_plan_status(
            session, kind, plan_no, expected_revision=payload.expected_revision, action=payload.action,
            actor_id=actor.actor_id, tasks=tasks,
        )
        journal.record(f"{kind}_plan", plan_no)
        return api.get_rebuilt_plan(session, kind, plan_no)

    return execute_operation(
        request_id, actor, f"plan_{payload.action}", payload, PlanEnvelope, perform, kind=kind, plan_no=plan_no,
    )


def set_freeze(plan_no, item_id, payload, *, request_id, actor):
    def perform(session, journal):
        api.set_rebuilt_plan_freeze(
            session, plan_no, item_id, expected_revision=payload.expected_revision, frozen=payload.frozen,
        )
        journal.record("production_plan", plan_no)
        return api.get_rebuilt_plan(session, "production", plan_no)

    action = "plan_freeze" if payload.frozen else "plan_unfreeze"
    return execute_operation(request_id, actor, action, payload, PlanEnvelope, perform, plan_no=plan_no, item_id=item_id)


def preparation_options(key, part_code):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        design = read_published_design(session, key)
        operations = execution_catalog(planning_nodes(session))
        routes = preparation_choices(design, part_code, operations)
        return {
            "data": [asdict(candidate) for candidate in routes],
            "qc_options": sorted(QC_NODES.intersection(operations)),
        }
