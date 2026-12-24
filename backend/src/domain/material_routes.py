from collections import defaultdict, deque
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from domain.errors import DomainViolation
from domain.plan_routes import (
    MAX_QUANTITY,
    RouteDesign,
    RouteKey,
    RouteNode,
    TargetRegistry,
    complete_product_materials,
    material_route_links,
)
from domain.production_operations import ENTRY_NODES, QC_NODES


@dataclass(frozen=True, slots=True)
class MaterialEntry:
    entry_point_code: str
    entry_kind: Literal["warehouse", "finished", "preparation"]
    route_id: int
    node_code: str | None
    part_code: str | None
    first_node_code: str | None


@dataclass(frozen=True, slots=True)
class InboundAmount:
    item_code: str
    item_kind: str
    quantity: int


@dataclass(frozen=True, slots=True)
class MaterialRoutes:
    design: RouteDesign
    nodes: Mapping[str, RouteNode]
    outgoing: Mapping[RouteKey, tuple[RouteKey, ...]]
    incoming: Mapping[RouteKey, tuple[RouteKey, ...]]

    def _work(self, key: RouteKey) -> bool:
        code = self.nodes[key[0]].operation_node_code
        return code is not None and code not in ENTRY_NODES | QC_NODES

    def _through_quality(
        self, key: RouteKey, links: Mapping[RouteKey, tuple[RouteKey, ...]],
    ) -> frozenset[RouteKey]:
        pending = deque(links.get(key, ()))
        visited: set[RouteKey] = set()
        tasks = set()
        while pending:
            target = pending.popleft()
            if target in visited:
                continue
            visited.add(target)
            if self._work(target):
                tasks.add(target)
            elif self.nodes[target[0]].operation_node_code in QC_NODES:
                pending.extend(links.get(target, ()))
        return frozenset(tasks)

    def _entry_key(self, entry: MaterialEntry, item_code: str) -> RouteKey:
        if entry.route_id == self.design.route_id:
            if entry.entry_kind == "preparation" and entry.part_code == item_code and entry.first_node_code is not None:
                key = entry.first_node_code, item_code
                if key in self.outgoing and self._work(key) and any(
                    self.nodes[node_code].part_code == item_code
                    for node_code, _ in self.incoming.get(key, ())
                ):
                    return key
            elif (
                entry.entry_kind in {'warehouse', 'finished'} and entry.node_code == entry.entry_point_code
                and self.design.entry_points.get(entry.entry_point_code) in (
                    {'OP-WAREHOUSE', 'OP-BUY'} if entry.entry_kind == 'warehouse' else {'OP-FINISHED'}
                )
            ):
                key = entry.entry_point_code, item_code
                if key in self.outgoing:
                    return key
        raise DomainViolation("material_entry_mismatch", "该物料不属于所选版号的入库点", "entry_point_code",
                              entry.entry_point_code, status_code=409)

    def eligible_stock_tasks(self, entry: MaterialEntry, item_code: str) -> frozenset[RouteKey]:
        if entry.entry_kind == "finished":
            return frozenset()
        key = self._entry_key(entry, item_code)
        if entry.entry_kind == "preparation":
            return self._through_quality(key, self.outgoing) | {key}
        return self._through_quality(key, self.incoming) | frozenset(
            target for target in self.outgoing[key] if self._work(target)
        )

    def inbound_amount(
        self, entry: MaterialEntry, source_node_code: str, source_item_code: str, source_quantity: int,
    ) -> InboundAmount:
        key = self._entry_key(entry, source_item_code)
        source = source_node_code, source_item_code
        via_quality = any(
            self.nodes[quality[0]].operation_node_code in QC_NODES and key in self.outgoing[quality]
            for quality in self.outgoing.get(source, ())
        )
        if not (source == key if entry.entry_kind == "preparation" else via_quality and self._work(source)):
            raise DomainViolation("inbound_source_mismatch", "该工序任务没有通往此入库点的质检交接", "entry_point_code",
                                  entry.entry_point_code, status_code=409)
        if type(source_quantity) is not int or not 1 <= source_quantity <= MAX_QUANTITY:
            raise DomainViolation("inbound_quantity_invalid", "入库来源数量须为允许范围内的正整数", "quantity")
        if entry.entry_kind != "finished":
            return InboundAmount(source_item_code, self.design.material_kinds[source_item_code], source_quantity)
        finished = [number for number, kind in self.design.material_kinds.items() if kind == "finished"]
        if len(finished) != 1 or source_item_code not in complete_product_materials(self.design, (source_item_code,)):
            raise DomainViolation("finished_inbound_material_incomplete", "成品入库物料须覆盖全部配件 BOM", "entry_point_code",
                                  entry.entry_point_code, status_code=409)
        if self.design.material_kinds.get(source_item_code) != "assembly":
            raise DomainViolation("finished_inbound_assembly_required", "成品入库须接收最终装配体", "item_code")
        return InboundAmount(finished[0], "finished", source_quantity)

    def manual_processing_nodes(self, entry: MaterialEntry | None, item_code: str) -> list[str]:
        """Follow the selected material back to its creation, never into consumed components."""
        finished = self.design.material_kinds[item_code] == "finished"
        if entry is None:
            starts = [key for key in self.outgoing if key[1] == item_code or (
                finished and self.nodes[key[0]].operation_node_code == "OP-FINISHED"
            )]
        else:
            starts = [key for key in self.outgoing if key[0] == entry.node_code and (finished or key[1] == item_code)]
        pending = deque(starts)
        visited = set()
        while pending:
            key = pending.popleft()
            if key in visited:
                continue
            visited.add(key)
            pending.extend(source for source in self.incoming.get(key, ()) if source[1] == key[1])
        return [key[0] for key in self.outgoing if key in visited and self._work(key)
                and self.nodes[key[0]].operation_node_code != "OP-BUY"]

    def validate_manual_entry(self, entry: MaterialEntry | None, item_code: str, bin_kind: str) -> str:
        kind = self.design.material_kinds.get(item_code)
        valid = (
            (bin_kind == "material" and kind in {"part", "assembly"})
            or (bin_kind == "finished" and kind == "finished")
            or (bin_kind == "scrap" and kind is not None and entry is None)
        )
        if not valid:
            raise DomainViolation("manual_stock_material_mismatch", "物料与所选仓位类型不匹配", "item_code")
        if entry is not None:
            if kind == "finished":
                self._validate_manual_finished_entry(entry)
            else:
                if entry.entry_kind not in {"warehouse", "preparation"}:
                    raise DomainViolation("manual_stock_entry_mismatch", "配件和装配体须使用物料入库点", "entry_point_code")
                self._entry_key(entry, item_code)
        return kind

    def _validate_manual_finished_entry(self, entry: MaterialEntry) -> None:
        candidates = [
            item_code for node_code, item_code in self.outgoing
            if node_code == entry.node_code
        ]
        complete = complete_product_materials(self.design, candidates)
        if entry.entry_kind != "finished" or not complete:
            raise DomainViolation("manual_stock_finished_entry_invalid", "该入库点没有完整的成品入库路线", "entry_point_code")
        self._entry_key(entry, min(complete))

    def internal_transfer_lanes(
        self, source_node_code: str, source_item_code: str, target_node_code: str, target_task_item_code: str,
    ) -> tuple[str | None, ...]:
        source = source_node_code, source_item_code
        target = target_node_code, target_task_item_code
        if source_node_code != target_node_code and source in self.outgoing and target in self.outgoing and (
            self._work(source) and self._work(target)
        ):
            next_nodes = self.outgoing[source]
            types = {
                self.nodes[quality[0]].operation_node_code for quality in next_nodes
                if self.nodes[quality[0]].operation_node_code in QC_NODES and target in self.outgoing[quality]
            }
            if target in next_nodes:
                if types:
                    raise DomainViolation(
                        "internal_transfer_route_ambiguous", "两工序同时存在直连和质检去向，请明确正式路线",
                        "target_task_id", target_node_code, status_code=409,
                    )
                return (None,)
            if types:
                return tuple(sorted(types))
        raise DomainViolation("internal_transfer_route_mismatch", "只能移交到本流程相邻的加工工序", "target_task_id",
                              target_node_code, status_code=409)


def compile_material_routes(design: RouteDesign, targets: TargetRegistry) -> MaterialRoutes:
    outgoing = material_route_links(design, targets)
    incoming = defaultdict(list)
    for source, links in outgoing.items():
        for target in links:
            incoming[target].append(source)
    return MaterialRoutes(
        design, {node.code: node for node in design.nodes}, outgoing,
        {target: tuple(sources) for target, sources in incoming.items()},
    )
