from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from typing import Protocol

from domain.version_routes import (
    ENTRY_NODES,
    AssemblyChild,
    validate_version_route,
)
from domain.errors import DomainViolation
from domain.production_operations import QC_NODES

MAX_QUANTITY = 9_007_199_254_740_991

type RouteKey = tuple[str | None, str]


class RouteNode(Protocol):
    code: str
    node_kind: str
    part_code: str | None
    operation_node_code: str | None
    assembly_code: str | None
    outsource_process: str | None


class RouteEdge(Protocol):
    code: str
    source_node_code: str
    target_node_code: str


@dataclass(frozen=True, slots=True)
class OperationDefinition:
    code: str
    department_code: str


type TargetRegistry = Mapping[str, OperationDefinition]


@dataclass(frozen=True, slots=True)
class RouteDesign:
    route_id: int
    nodes: Sequence[RouteNode]
    edges: Sequence[RouteEdge]
    part_quantities: Mapping[str, int]
    assemblies: Mapping[str, tuple[AssemblyChild, ...]]
    entry_points: Mapping[str, str]
    material_kinds: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class TaskSpec:
    node_code: str | None
    operation_node_code: str
    department_code: str
    item_code: str
    item_kind: str
    task_quantity: int
    preparation_qc_node_code: str | None = None

    @property
    def key(self) -> RouteKey:
        return self.node_code, self.item_code


@dataclass(frozen=True, slots=True)
class PlanRoute:
    tasks: tuple[TaskSpec, ...]
    successors: Mapping[RouteKey, tuple[RouteKey, ...]]
    main_inspection_tasks: frozenset[RouteKey]


@dataclass(frozen=True, slots=True)
class FormalPreparationEntry:
    entry_node_code: str
    qc_node_code: str | None
    operation_node_code: str


@dataclass(frozen=True, slots=True)
class PreparationChoice:
    first_node_code: str
    operation_node_code: str
    department_code: str
    entry_points: tuple[FormalPreparationEntry, ...]


@dataclass(frozen=True, slots=True)
class PreparationRoute:
    route: PlanRoute
    entry_node_code: str | None
    qc_node_code: str | None


@dataclass(frozen=True, slots=True)
class _Graph:
    nodes: dict[str, RouteNode]
    outgoing: dict[str, tuple[str, ...]]


def _quantity(quantity: int, *, node_code: str | None = None) -> int:
    if not 1 <= quantity <= MAX_QUANTITY:
        label = "工序任务数" if node_code else "计划数"
        raise DomainViolation("plan_quantity_out_of_range", f"{label}超过允许范围", "plan_quantity", node_code)
    return quantity


def _validated_graph(design: RouteDesign, targets: TargetRegistry) -> _Graph:
    assemblies = validate_version_route(
        design.nodes,
        design.edges,
        part_quantities=design.part_quantities,
        operation_nodes={key: target.department_code for key, target in targets.items()},
        complete=True,
    )
    saved_assemblies = {
        number: tuple(sorted(children, key=lambda child: (child.kind, child.item_code)))
        for number, children in design.assemblies.items()
    }
    if assemblies != saved_assemblies:
        raise DomainViolation("plan_assembly_bom_mismatch", "所选版本的流程与该表面效果的装配体 BOM 不一致", "version")
    for kind, materials in (("part", design.part_quantities), ("assembly", assemblies)):
        if missing := sorted(number for number in materials if design.material_kinds.get(number) != kind):
            raise DomainViolation("plan_material_missing", "所选版本缺少有效的物料档案", "version", missing[0])

    nodes = {node.code: node for node in design.nodes}
    for node in nodes.values():
        if node.operation_node_code in ENTRY_NODES and design.entry_points.get(node.code) != node.operation_node_code:
            raise DomainViolation("plan_entry_point_missing", "所选版本缺少正式入库点", "version", node.code)
    edges = defaultdict(set)
    for edge in design.edges:
        edges[edge.source_node_code].add(edge.target_node_code)
    return _Graph(nodes, {key: tuple(sorted(edges[key])) for key in nodes})


def _work_task(node: RouteNode, material: str, quantity: int, targets: TargetRegistry, item_kind: str) -> TaskSpec:
    operation = node.operation_node_code
    if operation is None or operation in ENTRY_NODES:
        raise DomainViolation("plan_operation_invalid", "该路线节点无法生成工序任务", "version", node.code)
    target = targets[operation]
    return TaskSpec(node.code, operation, target.department_code, material, item_kind,
                    _quantity(quantity, node_code=node.code))


def _material_states(graph: _Graph) -> dict[RouteKey, tuple[RouteKey, ...]]:
    pending = deque(sorted(
        (node.code, node.part_code) for node in graph.nodes.values() if node.part_code is not None
    ))
    states = {}
    while pending:
        key = pending.popleft()
        if key in states:
            continue
        node_code, material = key
        next_states = tuple(
            (target_no, graph.nodes[target_no].assembly_code or material)
            for target_no in graph.outgoing[node_code]
        )
        states[key] = next_states
        pending.extend(next_states)
    return states


def material_route_links(design: RouteDesign, targets: TargetRegistry) -> dict[RouteKey, tuple[RouteKey, ...]]:
    """Return real graph links, preserving each node's material and all inventory boundaries."""
    return _material_states(_validated_graph(design, targets))


def complete_product_materials(design: RouteDesign, material_numbers: Iterable[str]) -> frozenset[str]:
    @cache
    def parts_in(material: str) -> frozenset[str]:
        if material in design.part_quantities:
            return frozenset({material})
        return frozenset(part for child in design.assemblies.get(material, ()) for part in parts_in(child.item_code))

    required = frozenset(design.part_quantities)
    return frozenset(material for material in material_numbers if required and parts_in(material) == required)


def _require_finished_output(design: RouteDesign, graph: _Graph, states: Mapping[RouteKey, tuple[RouteKey, ...]]) -> None:
    if tuple(design.material_kinds.values()).count("finished") != 1:
        raise DomainViolation("plan_finished_material_missing", "所选版本缺少成品档案", "version")
    terminals = [(node_code, material) for node_code, material in states if graph.nodes[node_code].operation_node_code == "OP-FINISHED"]
    if not terminals:
        raise DomainViolation("plan_finished_entry_missing", "成品生产需要一条可到达的成品入库路线", "version")
    complete = complete_product_materials(design, (material for _, material in terminals))
    for node_code, material in terminals:
        if material not in complete or design.material_kinds.get(material) != 'assembly':
            raise DomainViolation("plan_finished_material_incomplete", "送成品入库的最终装配体必须覆盖全部配件 BOM",
                                  "version", node_code)


def _task_successors(
    states: Mapping[RouteKey, tuple[RouteKey, ...]], task_keys: set[RouteKey],
) -> dict[RouteKey, tuple[RouteKey, ...]]:
    successors = {}
    for key in sorted(task_keys):
        reachable = set()
        skipped = set()
        pending = deque(states[key])
        while pending:
            candidate = pending.popleft()
            if candidate in task_keys:
                reachable.add(candidate)
            elif candidate not in skipped:
                skipped.add(candidate)
                pending.extend(states[candidate])
        successors[key] = tuple(sorted(reachable))
    return successors


def derive_full_plan(design: RouteDesign, plan_quantity: int, operation_nodes: TargetRegistry) -> PlanRoute:
    _quantity(plan_quantity)
    graph = _validated_graph(design, operation_nodes)
    states = _material_states(graph)
    _require_finished_output(design, graph, states)
    tasks = {
        key: _work_task(graph.nodes[key[0]], key[1],
                        plan_quantity * design.part_quantities.get(key[1], 1), operation_nodes, design.material_kinds[key[1]])
        for key in states
        if graph.nodes[key[0]].operation_node_code is not None and graph.nodes[key[0]].operation_node_code not in ENTRY_NODES
    }
    successors = _task_successors(states, set(tasks))
    main_inspection_tasks = frozenset(
        key for key, targets in successors.items()
        if tasks[key].operation_node_code not in QC_NODES and any(tasks[target].operation_node_code in QC_NODES for target in targets)
    )
    return PlanRoute(tuple(tasks.values()), successors, main_inspection_tasks)


def downstream_task_keys(route: PlanRoute, start: RouteKey) -> frozenset[RouteKey]:
    if start not in route.successors:
        raise DomainViolation("plan_task_not_in_route", "工序任务已不在该计划明细的执行路线中", "task_id", status_code=409)
    reached = {start}
    pending = deque([start])
    while pending:
        for target in route.successors[pending.popleft()]:
            if target not in reached:
                reached.add(target)
                pending.append(target)
    return frozenset(reached)


def _formal_preparation_entries(graph: _Graph, first_code: str) -> tuple[FormalPreparationEntry, ...]:
    if graph.nodes[first_code].operation_node_code == "OP-BUY":
        return (FormalPreparationEntry(first_code, None, "OP-BUY"),)
    return tuple(
        FormalPreparationEntry(entry, qc_code, graph.nodes[qc_code].operation_node_code)
        for qc_code in graph.outgoing[first_code]
        if graph.nodes[qc_code].operation_node_code in QC_NODES
        for entry in graph.outgoing[qc_code]
        if graph.nodes[entry].operation_node_code == "OP-WAREHOUSE"
    )


def _preparation_choices(graph: _Graph, part_code: str, targets: TargetRegistry):
    origin = next((node for node in graph.nodes.values() if node.part_code == part_code), None)
    if origin is None:
        raise DomainViolation("preparation_part_missing", "所选配件没有可生产的流程起点", "part_code", part_code)
    choices = []
    for first_code in graph.outgoing[origin.code]:
        first = graph.nodes[first_code]
        operation = first.operation_node_code
        if operation is None or operation in ENTRY_NODES | QC_NODES or first.assembly_code is not None:
            continue
        choices.append(PreparationChoice(
            first_code, operation, targets[operation].department_code, _formal_preparation_entries(graph, first_code),
        ))
    return tuple(choices)


def preparation_choices(design: RouteDesign, part_code: str, operation_nodes: TargetRegistry):
    return _preparation_choices(_validated_graph(design, operation_nodes), part_code, operation_nodes)


def derive_part_plan(
    design: RouteDesign, part_code: str, first_node_code: str, plan_quantity: int,
    qc_node_code: str | None, operation_nodes: TargetRegistry, *, entry_node_code: str | None = None,
) -> PreparationRoute:
    _quantity(plan_quantity)
    graph = _validated_graph(design, operation_nodes)
    first = next((item for item in _preparation_choices(graph, part_code, operation_nodes)
                  if item.first_node_code == first_node_code), None)
    if first is None:
        raise DomainViolation("preparation_first_node_invalid", "请选择该配件路线上的有效首工序",
                              "first_node_code", first_node_code)
    first_task = _work_task(graph.nodes[first_node_code], part_code, plan_quantity, operation_nodes, "part")
    if first.entry_points:
        candidates = [entry for entry in first.entry_points if entry_node_code in {None, entry.entry_node_code}]
        if len(candidates) != 1:
            raise DomainViolation("preparation_entry_point_invalid", "请选择有明确质检节点的正式入库节点",
                                  "entry_node_code", entry_node_code)
        if qc_node_code is not None:
            raise DomainViolation("preparation_inspection_already_configured", "已配置入库质检，须沿用流程图", "qc_node_code")
        entry = candidates[0]
        if entry.qc_node_code is None:
            route = PlanRoute((first_task,), {first_task.key: ()}, frozenset({first_task.key}))
            return PreparationRoute(route, entry.entry_node_code, None)
        inspection = _work_task(graph.nodes[entry.qc_node_code], part_code, plan_quantity, operation_nodes, "part")
        route = PlanRoute((first_task, inspection),
                          {first_task.key: (inspection.key,), inspection.key: ()}, frozenset({first_task.key}))
        return PreparationRoute(route, entry.entry_node_code, None)
    if entry_node_code is not None:
        raise DomainViolation("preparation_entry_point_invalid", "该首工序没有可沿用的正式入库节点", "entry_node_code")
    if qc_node_code not in QC_NODES or qc_node_code not in operation_nodes:
        raise DomainViolation("preparation_inspection_required", "请选择具体的备料QC工序节点", "qc_node_code")
    target = operation_nodes[qc_node_code]
    inspection = TaskSpec(None, qc_node_code, target.department_code, part_code, "part", plan_quantity, qc_node_code)
    route = PlanRoute((first_task, inspection),
                      {first_task.key: (inspection.key,), inspection.key: ()}, frozenset({first_task.key}))
    return PreparationRoute(route, None, qc_node_code)
