from domain import permissions as p
from domain.plan_routes import downstream_task_keys
from domain.production_operations import QC_NODES
from domain.production_scope import workshop_scope
from modules.engineering.api import lock_rebuilt_product
from modules.engineering.node_api import planning_nodes, processing_scope_key, requires_process_set
from modules.engineering.planning_api import (
    operation_neighbors,
    process_sets,
    read_published_design,
)
from modules.errors import DomainError
from modules.organization.planning_catalog import add_process_names, process_locations, route_scope_labels
from modules.planning import plan_api as api
from schemas.plans import ScheduleEnvelope

from application.plans import execution_catalog, route_for_item
from application.operation_transaction import execute_operation
from core.database import SessionLocal


def list_tasks(**filters):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        response = api.list_rebuilt_operation_tasks(session, **filters)
        return response


def _read_task_route(session, context, placements):
    design = read_published_design(session, (context.product_code, context.finishing_code, context.version))
    if design.route_id != context.route_id:
        raise DomainError("plan_task_route_changed", "工序任务与计划版本的路线不一致", status_code=409)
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


def schedule_product(task_id, payload, *, request_id, actor):
    def perform(session, journal):
        result = api.update_product_schedule(
            session, task_id, expected_revision=payload.expected_revision, actor_role=actor.actor_role,
            dates=[(row.task_id, row.due_date) for row in payload.dates],
        )
        return _record_schedule(journal, task_id, result)

    return execute_operation(request_id, actor, "plan_schedule", payload, ScheduleEnvelope, perform, task_id=task_id)


def _matches_workshops(members, target, allowed):
    local = [member for member in members if member.department_code == target.department_code]
    return bool(local) and all(
        (target.group_code is None or member.group_code == target.group_code)
        and (allowed is None or member.workshop_code in allowed or (
            member.workshop_code is None and member.group_code == target.group_code == "G-ASSEMBLY" and bool(allowed)
        ))
        for member in local
    )


def _next_operations(session, context):
    task = context.task
    if context.first_node_code:
        # 配件备料只执行选中的首工序及其备料质检，不能套用整条产品路线。
        return sorted({row.operation_node_code for row in context.tasks
                       if row.department_code == "qc" and row.item_code == task.item_code})
    key = context.route_id, task.node_code
    _, after = operation_neighbors(session, {key}).get(key, ((), ()))
    return sorted(after)


def _eligible_sets(session, context, scope, *, lock=False):
    placements = planning_nodes(session, lock=lock)
    target = placements.get(context.task.operation_node_code)
    if target is None:
        raise DomainError("operation_node_missing", "工序节点定义不存在", status_code=409)
    key = processing_scope_key(target)
    if key is None:
        return None, [], None, []
    after = _next_operations(session, context)
    main_qc = next((code for code in after if code in QC_NODES), None)
    variants = process_sets(session, context.product_code, context.task.department_code, scope_key=key, lock=lock)
    locations = process_locations(session, {member["process_code"] for row in variants for member in row["members"]})
    candidates = []
    for variant in variants:
        steps = variant["members"]
        if not steps or (steps[-1]["inspection_after"] is None) != bool(main_qc):
            continue
        members = [locations.get(member["process_code"]) for member in variant["members"]]
        if not members or any(member is None or member.department_code != target.department_code for member in members):
            continue
        if _matches_workshops(members, target, workshop_scope(scope)):
            candidates.append(variant)
    add_process_names(session, candidates)
    return key, candidates, main_qc, after


def process_set_options(task_id, *, scope, selected_only):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        context = api.read_schedule_context(session, task_id, scope=scope)
        key, candidates, main_qc, after = _eligible_sets(session, context, scope)
        if selected_only:
            candidates = [row for row in candidates if row["id"] == context.task.process_set_id]
        department = context.task.department_code
        required = key is not None and requires_process_set(session, context.task.operation_node_code, department)
        task_scope = None
        if required:
            task_scope = next(({"kind": kind, "code": code, "label": label}
                               for kind, code, label in route_scope_labels(session, department)
                               if (kind, code) == key), None)
        return {
            "data": candidates,
            "main_qc_code": main_qc,
            "next_operations": after,
            "requires_process_set": required,
            "process_set_scope": task_scope,
            "process_set_locked": required and api.process_set_locked(session, task_id),
            "process_set_id": context.task.process_set_id,
            "plan_revision": context.revision,
        }


def select_process_set(task_id, payload, *, request_id, actor):
    selected_id = payload.process_set_id

    def perform(session, journal):
        p.require_grant(actor.permissions, p.ROUTE_CONFIGURE)
        original = api.read_schedule_context(session, task_id, scope=actor.scope)
        lock_rebuilt_product(session, original.product_code, shared=True)
        _, candidates, main_qc, _ = _eligible_sets(session, original, actor.scope, lock=True)
        eligible = {route["id"] for route in candidates}

        def validate(context):
            if selected_id not in eligible:
                ending = "末道工艺后应直接送主流程质检" if main_qc else "末道工艺后须配置自检或品质部检验"
                raise DomainError(
                    "process_set_not_eligible", f"路线不适用，请核对车间和检验设置。{ending}", status_code=409,
                    path="process_set_id",
                )

        result = api.set_rebuilt_process_set(
            session, task_id, expected_revision=payload.expected_revision, process_set_id=selected_id,
            validate_choice=validate, scope=actor.scope, actor_role=actor.actor_role,
        )
        return _record_schedule(journal, task_id, result)

    return execute_operation(
        request_id, actor, "plan_process_set", payload, ScheduleEnvelope, perform, task_id=task_id,
    )
