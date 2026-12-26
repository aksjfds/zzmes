"""Resolve optional process inspections and published main-graph QC tasks."""

from domain.execution_rules import InspectionTarget
from modules.engineering.node_api import planning_nodes
from modules.engineering.planning_api import (
    process_steps_by_set,
    read_published_designs,
)
from modules.errors import DomainError
from modules.organization.planning_catalog import process_locations
from modules.planning.execution_api import ExecutionConfiguration
from modules.planning.plan_api import read_schedule_contexts
from modules.planning.task_state_api import TaskReference

from application.plans import execution_catalog, route_for_item


def execution_configuration(session, task_id):
    return execution_configurations(session, [task_id])[task_id]


def execution_configurations(session, task_ids):
    contexts = read_schedule_contexts(session, task_ids)
    if not contexts:
        return {}
    versions = {i: (ctx.product_code, ctx.finishing_code, ctx.version) for i, ctx in contexts.items()}
    designs = read_published_designs(session, set(versions.values()))
    nodes = planning_nodes(session)
    sets = process_steps_by_set(session, {ctx.task.process_set_id for ctx in contexts.values()
                                          if ctx.task.process_set_id is not None})
    codes = {code for members in sets.values() for code in members}
    places = process_locations(session, codes, active_only=False) if codes else {}
    catalog = execution_catalog(nodes)
    routes = {}
    result = {}
    for task_id, context in contexts.items():
        design = designs[versions[task_id]]
        if design.route_id != context.route_id:
            raise DomainError("execution_route_changed", "任务与工程版本路线不一致", status_code=409)
        key = context.plan_type, context.plan_id, context.route_id
        if key not in routes:
            routes[key], _ = route_for_item(context, design, catalog, stored=True)
        result[task_id] = _configuration(context, design, routes[key], nodes, sets, places)
    return result


def _configuration(context, design, route, nodes, sets, places):
    row = context.task
    task = TaskReference(
        id=row.id, plan_type=context.plan_type, plan_id=context.plan_id, plan_no=context.plan_no,
        product_code=context.product_code, finishing_code=context.finishing_code, version=context.version,
        route_id=context.route_id, node_code=row.node_code, preparation_qc_node_code=row.preparation_qc_node_code,
        operation_node_code=row.operation_node_code, department_code=row.department_code,
        task_quantity=row.task_quantity, item_kind=row.item_kind, item_code=row.item_code, process_set_id=row.process_set_id,
    )
    successors = set(route.successors.get((task.node_code, task.item_code), ()))
    main_qc = [row for row in context.tasks if row.department_code == "qc"
               and (row.node_code, row.item_code) in successors]
    expected_qc = {(row.node_code, row.item_code): row.operation_node_code for row in route.tasks
                   if row.department_code == "qc" and (row.node_code, row.item_code) in successors}
    actual_qc = {(row.node_code, row.item_code): row.operation_node_code for row in main_qc}
    if actual_qc != expected_qc or len(main_qc) != len(expected_qc):
        raise DomainError("execution_qc_task_missing", "主流程质检任务不完整，不能跳过检验")
    members = {}
    if task.process_set_id is not None:
        members = sets.get((task.process_set_id, task.product_code, task.department_code))
        if not members:
            raise DomainError("execution_set_missing", "已选工艺路线版本不存在或为空")
        checks = tuple(members.values())
        if None in checks[:-1] or (checks[-1] is None) != bool(main_qc):
            raise DomainError("route_inspection_invalid", "工艺路线的检验配置与主流程不符，请重新配置工艺")
        if any(code not in places or places[code].department_code != task.department_code for code in members):
            raise DomainError("execution_process_missing", "路线内的工艺归属不完整")
    targets = [InspectionTarget(task.id, "process", code, place.workshop_code)
               for code, place in nodes.items() if place.department_code == "qc" and place.workshop_code]
    for qc in main_qc:
        place = nodes.get(qc.operation_node_code)
        if place is None or place.workshop_code is None:
            raise DomainError("execution_qc_workshop_missing", "主流程质检任务未配置检验车间")
        targets.append(InspectionTarget(qc.id, "main", qc.operation_node_code, place.workshop_code))
    node = next((node for node in design.nodes if node.code == task.node_code), None)
    components = design.assemblies.get(task.item_code, ()) if node and node.assembly_code == task.item_code else ()
    if node and node.assembly_code == task.item_code and not components:
        raise DomainError("execution_assembly_bom_missing", "组装节点缺少实际装配体BOM")
    return ExecutionConfiguration(task, tuple(members), tuple(components), tuple(targets), bool(main_qc),
                                  inspection_after=tuple(members.values()),
                                  outsource_process=node.outsource_process if node else None)
