"""Resolve real internal QC steps and published main-graph QC tasks."""

from domain.execution_rules import ExecutionStep, InspectionTarget, require_actual_route
from modules.engineering.node_api import planning_nodes
from modules.engineering.rebuilt_planning_api import (
    processing_routes,
    read_published_design,
)
from modules.errors import DomainError
from modules.organization.planning_catalog import process_locations
from modules.planning.execution_api import ExecutionConfiguration
from modules.planning.plan_api import read_schedule_context
from modules.planning.task_state_api import discover_task_references

from application.plans_rebuilt import execution_catalog, route_for_item


def execution_configuration(session, task_id):
    context = read_schedule_context(session, task_id)
    task, = discover_task_references(session, (task_id,))
    design = read_published_design(session, (task.product_code, task.version, task.edition))
    if design.route_id != task.route_id:
        raise DomainError("execution_route_changed", "任务与工程版号路线不一致", status_code=409)
    nodes = planning_nodes(session)
    route, _ = route_for_item(context, design, execution_catalog(nodes), stored=True)
    successors = set(route.successors.get((task.node_code, task.item_code), ()))
    main_qc = [row for row in context.tasks if row.department_code == "qc"
               and (row.node_code, row.item_code) in successors]
    expected_qc = {(row.node_code, row.item_code): row.operation_node_code for row in route.tasks
                   if row.department_code == "qc" and (row.node_code, row.item_code) in successors}
    actual_qc = {(row.node_code, row.item_code): row.operation_node_code for row in main_qc}
    if actual_qc != expected_qc or len(main_qc) != len(expected_qc):
        raise DomainError("execution_qc_task_missing", "主路线要求的实际QC任务不完整，不能跳过检验")
    raw_steps, steps = (), ()
    if task.processing_route_id is not None:
        selected = next((row for row in processing_routes(session, task.product_code, task.department_code)
                         if row["id"] == task.processing_route_id), None)
        if selected is None:
            raise DomainError("execution_processing_route_missing", "任务选择的内部路线版本不存在")
        raw_steps = selected["steps"]
        if not raw_steps:
            raise DomainError("execution_processing_route_empty", "已选内部路线必须有实际步骤")
        places = process_locations(session, {row["process_code"] for row in raw_steps}, active_only=False)
        if set(places) != {row["process_code"] for row in raw_steps}:
            raise DomainError("execution_route_process_missing", "内部路线的工艺归属不完整")
        steps = tuple(ExecutionStep(row["step_no"], row["process_code"], places[row["process_code"]].department_code,
                                    places[row["process_code"]].workshop_code) for row in raw_steps)
        require_actual_route(steps, task.department_code)
        if main_qc and steps[-1].department_code == "qc":
            raise DomainError("execution_duplicate_final_qc", "主流程已有QC，内部路线末步不能重复配置QC")
    targets = []
    for step in steps:
        if step.department_code == "qc":
            definitions = [code for code, place in nodes.items() if place.department_code == "qc"
                           and place.workshop_code == step.workshop_code]
            if len(definitions) != 1:
                raise DomainError("execution_internal_qc_ambiguous", "内部QC车间须对应明确的QC工序定义")
            targets.append(InspectionTarget(task.id, step.step_no, definitions[0], step.workshop_code))
    for qc in main_qc:
        place = nodes.get(qc.operation_node_code)
        if place is None or place.workshop_code is None:
            raise DomainError("execution_qc_workshop_missing", "独立QC任务缺少实际检验车间")
        targets.append(InspectionTarget(qc.id, None, qc.operation_node_code, place.workshop_code))
    node = next((node for node in design.nodes if node.code == task.node_code), None)
    components = design.assemblies.get(task.item_code, ()) if node and node.assembly_code == task.item_code else ()
    if node and node.assembly_code == task.item_code and not components:
        raise DomainError("execution_assembly_bom_missing", "组装节点缺少实际装配体BOM")
    return ExecutionConfiguration(task, steps, tuple(components), tuple(targets), bool(main_qc),
                                  frozenset(code for code, kind in design.material_kinds.items() if kind == "part"))
