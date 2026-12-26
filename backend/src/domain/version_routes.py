from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from domain.errors import DomainViolation
from domain.outsourcing import OUTSOURCE_PROCESS_NAMES
from domain.production_operations import ASSEMBLY_NODES, ENTRY_NODES, QC_NODES


@dataclass(frozen=True)
class AssemblyChild:
    kind: str
    item_code: str
    usage_quantity: int


def _node_error(code, message, node_code):
    return DomainViolation(code, message, path='nodes', element_id=node_code)


def _edge_error(code, message, edge_code):
    return DomainViolation(code, message, path='edges', element_id=edge_code)


def _check_node(node, part_quantities, operation_nodes, *, draft):
    if node.node_kind == 'pending_qc':
        if draft and all(value is None for value in (
            node.part_code, node.operation_node_code, node.assembly_code, node.outsource_process,
        )):
            return
        raise _node_error('route_qc_type_missing', '请双击 QC 节点选择检验类型', node.code)
    if node.node_kind == 'part':
        if node.part_code not in part_quantities:
            raise _node_error('route_part_missing', '配件起点必须引用该表面效果的配件 BOM', node.code)
        if any(value is not None for value in (
            node.operation_node_code, node.assembly_code, node.outsource_process,
        )):
            raise _node_error('route_part_fields_invalid', '配件节点只能填写配件与画布属性', node.code)
        return
    if node.node_kind != 'operation' or node.part_code is not None:
        raise _node_error('route_node_kind_invalid', '工序节点不能填写配件', node.code)
    if node.operation_node_code not in operation_nodes:
        raise _node_error('route_operation_missing', '未找到该工序节点定义', node.code)
    if node.operation_node_code == 'OP-OUTSOURCE':
        if node.outsource_process not in OUTSOURCE_PROCESS_NAMES and not (draft and node.outsource_process is None):
            raise _node_error('route_outsource_invalid', '请选择外发加工工序', node.code)
    elif node.outsource_process is not None:
        raise _node_error('route_outsource_invalid', '只有外发节点可以配置外发加工工序', node.code)
    if node.assembly_code is not None and node.operation_node_code not in ASSEMBLY_NODES:
        raise _node_error('route_assembly_operation_invalid', '只有焊接和装配工序可以产出装配体', node.code)


def check_route_references(nodes, edges, part_quantities, operation_nodes, *, draft=False):
    """Keep even an unfinished graph safe to reopen in the editor."""
    by_no = {}
    part_nodes = set()
    for node in nodes:
        if node.code in by_no:
            raise _node_error('duplicate_route_node', '节点编号不能重复', node.code)
        _check_node(node, part_quantities, operation_nodes, draft=draft)
        if node.node_kind == 'part':
            if node.part_code in part_nodes:
                raise _node_error('duplicate_route_part', '同一配件只能有一个起点', node.code)
            part_nodes.add(node.part_code)
        by_no[node.code] = node

    edge_nos = set()
    for edge in edges:
        if edge.code in edge_nos or edge.code in by_no:
            raise _edge_error('duplicate_route_edge', '连线编号不能重复或与节点编号相同', edge.code)
        edge_nos.add(edge.code)
        source, target = edge.source_node_code, edge.target_node_code
        if source not in by_no or target not in by_no:
            raise _edge_error('route_endpoint_missing', '连线的两端必须引用该路线中的节点', edge.code)
    return by_no


def _index_route(nodes, edges, part_quantities, operation_nodes):
    by_no = check_route_references(nodes, edges, part_quantities, operation_nodes)
    incoming = {key: set() for key in by_no}
    outgoing = {key: set() for key in by_no}
    for edge in edges:
        source, target = edge.source_node_code, edge.target_node_code
        if target in outgoing[source]:
            raise _edge_error('duplicate_route_connection', '同一对节点不能重复连线', edge.code)
        if by_no[target].node_kind == 'part':
            raise _edge_error('route_part_has_input', '配件节点是路线起点，不能有输入线', edge.code)
        incoming[target].add(source)
        outgoing[source].add(target)
    _validate_route_order(by_no, incoming, outgoing)
    _validate_node_connections(by_no, incoming, outgoing)
    _validate_department_transfers(by_no, outgoing, operation_nodes)
    return by_no, incoming, outgoing


def _validate_route_order(by_no, incoming, outgoing):
    remaining = {code: len(sources) for code, sources in incoming.items()}
    pending = deque(sorted(code for code, count in remaining.items() if count == 0))
    visited = 0
    while pending:
        source = pending.popleft()
        visited += 1
        for target in sorted(outgoing[source]):
            remaining[target] -= 1
            if remaining[target] == 0:
                pending.append(target)
    if visited != len(by_no):
        code = min(code for code, count in remaining.items() if count > 0)
        raise _node_error('route_cycle', '路线不能循环回到同一实际节点，重复工序请使用独立节点', code)


def _validate_node_connections(by_no, incoming, outgoing):
    for code, node in by_no.items():
        if node.operation_node_code == 'OP-BUY':
            if any(by_no[source].node_kind != 'part' for source in incoming[code]):
                raise _node_error('purchase_origin', '外购入库须直接连接配件', code)
            if any(by_no[target].operation_node_code in QC_NODES | ENTRY_NODES for target in outgoing[code]):
                raise _node_error('purchase_target', '外购入库已含质检和入库，请直接连接后续工序', code)
        if node.operation_node_code in ENTRY_NODES and any(
            by_no[source].operation_node_code not in QC_NODES for source in incoming[code]
        ):
            raise _node_error('route_qc_before_entry', '入库必须紧接 QC 工序', code)
        if node.operation_node_code == 'OP-FINISHED' and outgoing[code]:
            raise _node_error('route_finished_has_output', '成品入库不能再接加工工序', code)
        if node.operation_node_code in QC_NODES and any(
            by_no[source].node_kind == 'part' for source in incoming[code]
        ):
            raise _node_error('route_qc_before_production', '配件须先经过生产工序再送检', code)


def _reachable_from_parts(by_no, outgoing):
    reachable = {node_code for node_code, node in by_no.items() if node.node_kind == 'part'}
    pending = deque(sorted(reachable))
    while pending:
        source = pending.popleft()
        if by_no[source].operation_node_code == 'OP-FINISHED':
            continue
        for target in sorted(outgoing[source] - reachable):
            reachable.add(target)
            pending.append(target)
    return reachable


def _validate_complete_route(by_no, incoming, outgoing, reachable):
    if not any(node_code in reachable and node.node_kind == 'operation' for node_code, node in by_no.items()):
        raise DomainViolation('route_production_missing', '发布前请连接配件起点和生产工序', path='nodes')
    for node_code, node in by_no.items():
        if node_code not in reachable or (node.node_kind == 'part' and not outgoing[node_code]):
            raise _node_error('route_node_disconnected', '发布前请把节点接到配件的加工路线', node_code)
        if node.operation_node_code in ENTRY_NODES and not incoming[node_code]:
            raise _node_error('route_qc_before_entry', '入库必须紧接 QC 工序', node_code)


def _validate_department_transfers(by_no, outgoing, operation_nodes):
    for node_code, node in by_no.items():
        operation = node.operation_node_code
        if operation in {None, 'OP-BUY'} or operation in ENTRY_NODES or operation in QC_NODES:
            continue
        department = operation_nodes[operation]
        pending = deque(sorted(outgoing[node_code]))
        visited = set()
        while pending:
            target_no = pending.popleft()
            if target_no in visited:
                continue
            visited.add(target_no)
            target = by_no[target_no]
            if target.operation_node_code in ENTRY_NODES:
                continue
            if target.operation_node_code in QC_NODES:
                pending.extend(sorted(outgoing[target_no] - visited))
                continue
            if operation_nodes[target.operation_node_code] != department:
                raise _node_error(
                    'route_cross_department_without_entry',
                    f'从 {operation} 到 {target.operation_node_code} 跨部门流转前须经过 QC 和入库',
                    target_no,
                )


def _material_inputs(by_no, outgoing, reachable):
    inputs = {node_code: set() for node_code in by_no}
    pending = deque()
    for node_code in sorted(reachable):
        node = by_no[node_code]
        if node.node_kind == 'part':
            pending.append((node_code, ('part', node.part_code)))
        elif node.assembly_code is not None:
            pending.append((node_code, ('assembly', node.assembly_code)))

    while pending:
        source, material = pending.popleft()
        for target in sorted(outgoing[source]):
            if material in inputs[target]:
                continue
            inputs[target].add(material)
            # An assembly producer passes its own output to the next process.
            if by_no[target].assembly_code is None and by_no[target].operation_node_code != 'OP-FINISHED':
                pending.append((target, material))
    return inputs


def _direct_children(materials, part_quantities):
    return tuple(
        AssemblyChild(kind, number, part_quantities[number] if kind == 'part' else 1)
        for kind, number in sorted(materials)
    )


def assign_assembly_outputs(
    nodes,
    edges,
    *,
    part_quantities: Mapping[str, int],
    operation_nodes: Mapping[str, str],
    allocate: Callable[[str, tuple[AssemblyChild, ...]], str],
):
    """Assign output identities at unambiguous acyclic joins, in graph order."""
    by_no, incoming, outgoing = _index_route(nodes, edges, part_quantities, operation_nodes)
    pending = deque(sorted(node_code for node_code in by_no if not incoming[node_code]))
    outputs = {}
    edits = {}
    while pending:
        node_code = pending.popleft()
        if node_code in outputs:
            continue
        node = by_no[node_code]
        materials = set().union(*(outputs[source] for source in incoming[node_code]))
        if node.node_kind == 'part':
            materials = {('part', node.part_code)}
        elif node.operation_node_code == 'OP-FINISHED':
            materials = set()
        elif node.operation_node_code in ASSEMBLY_NODES:
            assembly_code = node.assembly_code
            if assembly_code is None and len(materials) > 1:
                assembly_code = allocate(node_code, _direct_children(materials, part_quantities))
                edits[node_code] = node.model_copy(update={'assembly_code': assembly_code})
            if assembly_code is not None and materials:
                materials = {('assembly', assembly_code)}
        outputs[node_code] = materials
        pending.extend(sorted(target for target in outgoing[node_code] if incoming[target] <= outputs.keys()))
    return [edits.get(node.code, node) for node in nodes]


def _assemble_bom(by_no, inputs, part_quantities, *, complete):
    bom = {}
    producers = {}
    for node_code, node in by_no.items():
        materials = inputs[node_code]
        assembly_code = node.assembly_code
        if assembly_code is None:
            if complete and node.operation_node_code in ASSEMBLY_NODES and len(materials) > 1:
                raise _node_error('route_assembly_output_missing', '汇合多个物料的工序须指定产出装配体', node_code)
            continue
        if not materials:
            if complete:
                raise _node_error('route_assembly_input_missing', '装配体须接入直接子件', node_code)
            continue
        children = _direct_children(materials, part_quantities)
        if assembly_code in bom and bom[assembly_code] != children:
            raise _node_error('route_assembly_bom_conflict', '同一装配体的直接子件必须一致', node_code)
        producers.setdefault(assembly_code, node_code)
        bom[assembly_code] = children

    _check_assembly_composition(bom, producers)
    return dict(sorted(bom.items()))


def _check_assembly_composition(bom, producers):
    parts_by_assembly = {}
    visiting = set()

    def collect_parts(assembly_code):
        if assembly_code in visiting:
            raise _node_error('route_assembly_cycle', '装配体不能直接或间接包含自身', producers[assembly_code])
        if assembly_code in parts_by_assembly:
            return parts_by_assembly[assembly_code]
        visiting.add(assembly_code)
        parts = set()
        for child in bom.get(assembly_code, ()):
            child_parts = {child.item_code} if child.kind == 'part' else collect_parts(child.item_code)
            if parts & child_parts:
                raise _node_error(
                    'route_assembly_overlap', '直接子件重复包含同一个配件，请调整装配路线', producers[assembly_code],
                )
            parts.update(child_parts)
        visiting.remove(assembly_code)
        parts_by_assembly[assembly_code] = parts
        return parts

    for assembly_code in bom:
        collect_parts(assembly_code)


def validate_version_route(
    nodes,
    edges,
    *,
    part_quantities: Mapping[str, int],
    operation_nodes: Mapping[str, str],
    complete: bool = False,
) -> dict[str, tuple[AssemblyChild, ...]]:
    """Validate a normalized route and derive finishing_code-level direct assembly components."""
    by_no, incoming, outgoing = _index_route(nodes, edges, part_quantities, operation_nodes)
    reachable = _reachable_from_parts(by_no, outgoing)
    if complete:
        _validate_complete_route(by_no, incoming, outgoing, reachable)
    inputs = _material_inputs(by_no, outgoing, reachable)
    return _assemble_bom(by_no, inputs, part_quantities, complete=complete)
