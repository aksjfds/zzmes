from domain import permissions as p
from domain.plan_routes import downstream_task_keys
from domain.production_scope import workshop_scope
from modules.engineering.api import lock_rebuilt_product
from modules.engineering.node_api import planning_nodes
from modules.engineering.rebuilt_planning_api import (
    processing_routes,
    read_published_design,
)
from modules.errors import DomainError
from modules.organization.planning_catalog import process_locations
from modules.planning import plan_api as api
from schemas.rebuilt_plans import ScheduleEnvelope

from application.plans_rebuilt import execution_catalog, route_for_item
from application.rebuilt_operations import execute_operation
from database import SessionLocal


def list_tasks(**filters):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        response = api.list_rebuilt_operation_tasks(session, **filters)
        return response


def _read_task_route(session, context, placements):
    design = read_published_design(session, (context.product_code, context.version, context.edition))
    if design.route_id != context.route_id:
        raise DomainError("plan_task_route_changed", "工序任务与计划版号的路线不一致", status_code=409)
    route, _ = route_for_item(context, design, execution_catalog(placements), stored=True)
    return route


def _task_key(task):
    return task.node_code, task.item_code


def _downstream(session, context):
    route = _read_task_route(session, context, planning_nodes(session))
    return downstream_task_keys(route, _task_key(context.task))


def schedule_context(task_id):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        selected = api.read_schedule_context(session, task_id)
        downstream = _downstream(session, selected)
        return api.schedule_envelope(selected, (task for task in selected.tasks if _task_key(task) in downstream))


def _record_schedule(journal, task_id, result):
    match = result["data"]
    journal.record(f"{match['plan_type']}_plan", match["plan_no"])
    return result


def schedule(task_id, payload, *, request_id, actor):
    def perform(session, journal):
        result = api.update_rebuilt_schedule(
            session, task_id, expected_revision=payload.expected_revision, due_date=payload.due_date,
            successors=lambda context: _downstream(session, context), actor_role=actor.actor_role,
        )
        return _record_schedule(journal, task_id, result)

    return execute_operation(request_id, actor, "plan_schedule", payload, ScheduleEnvelope, perform, task_id=task_id)


def _matches_workshops(record, steps, target, allowed):
    local = [step for step in steps if step.department_code == target.department_code]
    if record["scope_kind"] == "department" and record["scope_code"] != target.department_code:
        return False
    return bool(local) and all(
        (target.workshop_code is None or step.workshop_code == target.workshop_code)
        and (target.group_code is None or step.group_code == target.group_code)
        and (record["scope_kind"] != "workshop" or step.workshop_code == record["scope_code"])
        and (record["scope_kind"] != "group" or step.group_code == record["scope_code"])
        and (allowed is None or step.workshop_code in allowed)
        for step in local
    )


def _eligible_routes(session, context, scope, *, lock=False):
    variants = processing_routes(session, context.product_code, context.task.department_code, lock=lock)
    placements = planning_nodes(session)
    target = placements.get(context.task.operation_node_code)
    if target is None:
        raise DomainError("operation_node_missing", "工序节点定义不存在", status_code=409)
    route = _read_task_route(session, context, placements)
    blocks_tail_check = _task_key(context.task) in route.main_inspection_tasks
    locations = process_locations(session, {step["process_code"] for row in variants for step in row["steps"]})
    candidates = []
    for variant in variants:
        steps = [locations.get(step["process_code"]) for step in variant["steps"]]
        if not steps or any(step is None or step.department_code not in {target.department_code, "qc"} for step in steps):
            continue
        if blocks_tail_check and steps[-1].department_code == "qc":
            continue
        if _matches_workshops(variant, steps, target, workshop_scope(scope)):
            candidates.append(variant)
    return candidates


def processing_route_options(task_id, *, scope):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        context = api.read_schedule_context(session, task_id, scope=scope)
        return {
            "data": _eligible_routes(session, context, scope),
            "processing_route_id": context.task.processing_route_id,
            "plan_revision": context.revision,
        }


def select_processing_route(task_id, payload, *, request_id, actor):
    selected_id = payload.processing_route_id

    def perform(session, journal):
        p.require_grant(actor.permissions, p.GRIND_ASSIGN)
        original = api.read_schedule_context(session, task_id, scope=actor.scope)
        lock_rebuilt_product(session, original.product_code, shared=True)
        eligible = {route["id"] for route in _eligible_routes(session, original, actor.scope, lock=True)}

        def validate(context):
            if selected_id is None:
                return
            if selected_id not in eligible:
                raise DomainError(
                    "processing_route_not_eligible", "该内部路线不适用于当前工序、车间或质检安排", status_code=409,
                    path="processing_route_id",
                )

        result = api.set_rebuilt_processing_route(
            session, task_id, expected_revision=payload.expected_revision, processing_route_id=selected_id,
            validate_choice=validate, scope=actor.scope, actor_role=actor.actor_role,
        )
        return _record_schedule(journal, task_id, result)

    return execute_operation(
        request_id, actor, "plan_processing_route", payload, ScheduleEnvelope, perform, task_id=task_id,
    )
