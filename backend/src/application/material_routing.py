"""Resolve actual published routes through engineering and planning public boundaries."""

from dataclasses import replace

from domain.errors import DomainViolation
from domain.material_moves import FREEZE_WAREHOUSE, warehouse_purpose
from domain.material_routes import MaterialEntry, compile_material_routes
from modules.engineering.node_api import planning_nodes
from modules.engineering.planning_api import (
    read_material_entries,
    read_published_design,
)
from modules.errors import DomainError
from modules.planning.plan_api import read_schedule_context

from application.plans import execution_catalog


class MaterialPolicy:
    def __init__(self, session, *, bin_codes=()):
        self.session = session
        self.bin_codes = tuple(bin_codes)
        self.catalog = execution_catalog(planning_nodes(session))
        self.routes = {}
        self.entries = {}
        self.contexts = {}

    def context(self, task):
        if task.id not in self.contexts:
            self.contexts[task.id] = read_schedule_context(self.session, task.id)
        return self.contexts[task.id]

    def route(self, task):
        key = task.product_code, task.finishing_code, task.version
        if key not in self.routes:
            self.routes[key] = compile_material_routes(read_published_design(self.session, key), self.catalog)
            self.entries[key] = read_material_entries(self.session, key)
        route = self.routes[key]
        if task.route_id != route.design.route_id:
            raise DomainError("material_route_changed", "任务与已发布工程版本路线不一致")
        return route

    def entry(self, task, progress, item_code):
        route = self.route(task)
        if progress.route_id != route.design.route_id:
            raise DomainError("material_route_mismatch", "物料进度与任务不属于同一版本路线")
        if progress.preparation_first_node_code is not None:
            if progress.entry_point_code != f"preparation:{progress.preparation_first_node_code}":
                raise DomainError("material_preparation_entry_mismatch", "备料入库归组与实际首工序不一致")
            return MaterialEntry(progress.entry_point_code, "preparation", progress.route_id, None,
                                 item_code, progress.preparation_first_node_code)
        entry = self.entries[task.product_code, task.finishing_code, task.version].get(progress.entry_node_code)
        if entry is None or entry.entry_point_code != progress.entry_point_code:
            raise DomainError("material_entry_required", "物料没有可领用的真实入库归组")
        return entry

    def eligible(self, stock, progress, task):
        if ((stock.product_code, stock.finishing_code, stock.version) != (task.product_code, task.finishing_code, task.version)
                or task.department_code in {"qc", "warehouse", "purchase"}):
            return False
        if progress.freeze_task_id is not None:
            return progress.freeze_task_id == task.id and progress.route_id == task.route_id
        if task.department_code == "stamp" or task.node_code in progress.completed_operations or progress.entry_point_code is None:
            return False
        route = self.route(task)
        return (task.node_code, task.item_code) in route.eligible_stock_tasks(self.entry(task, progress, stock.item_code),
                                                                           stock.item_code)

    def request_limits(self, task):
        route = self.route(task)
        limits = {task.item_code: task.task_quantity}
        node = route.nodes.get(task.node_code)
        if node and node.assembly_code == task.item_code:
            components = route.design.assemblies.get(task.item_code)
            if not components:
                raise DomainError("execution_assembly_bom_missing", "组装节点缺少实际装配体BOM")
            for part in components:
                limits[part.item_code] = task.task_quantity * part.usage_quantity
        return limits

    def request(self, stock, progress, task):
        if not self.eligible(stock, progress, task):
            raise DomainError("material_request_route_denied", "所选物料不能领用到该实际工序任务")

    def transfer(self, source, target, stock, progress):
        route = self.route(source)
        if ((source.product_code, source.finishing_code, source.version) != (target.product_code, target.finishing_code, target.version)
                or source.route_id != target.route_id or source.plan_type != target.plan_type or source.plan_id != target.plan_id
                or source.node_code not in progress.completed_operations
                or target.node_code in progress.completed_operations):
            raise DomainError("material_transfer_progress_denied", "只能将已完成工序物料移至同一计划明细的相邻未完成任务")
        if route.internal_transfer_lanes(source.node_code, stock.item_code, target.node_code, target.item_code) != (None,):
            raise DomainError("material_transfer_qc_required", "移料前须先完成主流程质检")

    def inbound(self, task, inspection, stock, progress, quantity, entry_point_code):
        if inspection.inspection_type == "freeze":
            if entry_point_code is not None or task.id != inspection.task_id or task.route_id != progress.route_id:
                raise DomainError("freeze_inbound_invalid", "冻结转仓须保留原任务和加工进度")
            return stock.item_code, replace(progress, freeze_task_id=task.id), "material"
        route = self.route(task)
        context = self.context(task)
        quality = next((row for row in context.tasks if row.id == inspection.qc_task_id), None)
        if (quality is None or quality.id == task.id or quality.department_code != "qc"
                or task.node_code not in progress.completed_operations):
            raise DomainError("warehouse_independent_qc_required", "本计划须通过主流程质检后才能入库")
        if context.item_kind == "part":
            if entry_point_code != context.entry_point_code:
                raise DomainError("preparation_entry_mismatch", "配件备料须使用计划确定的入库归组")
            if context.entry_node_code is None:
                if (quality.node_code is not None or quality.preparation_qc_node_code != context.qc_node_code
                        or task.node_code != context.first_node_code or stock.item_code != context.part_code):
                    raise DomainError("preparation_qc_mismatch", "请使用备料计划指定的质检任务")
                entry = MaterialEntry(context.entry_point_code, "preparation", task.route_id, None,
                                      context.part_code, context.first_node_code)
            else:
                entry = self.entries[task.product_code, task.finishing_code, task.version].get(entry_point_code)
        else:
            entry = self.entries[task.product_code, task.finishing_code, task.version].get(entry_point_code)
        if entry is None:
            raise DomainError("warehouse_entry_missing", "请选择本版本的真实入库节点")
        if entry.entry_kind != "preparation":
            source_key = task.node_code, stock.item_code
            quality_key = quality.node_code, stock.item_code
            if (quality_key not in route.outgoing.get(source_key, ())
                    or (entry.node_code, stock.item_code) not in route.outgoing.get(quality_key, ())):
                raise DomainError("warehouse_qc_path_mismatch", "当前质检工序无法转入所选入库节点")
        amount = route.inbound_amount(entry, task.node_code, stock.item_code, quantity)
        spec = replace(progress, entry_point_code=entry.entry_point_code, entry_node_code=entry.node_code,
                       preparation_first_node_code=entry.first_node_code)
        return amount.item_code, spec, "finished" if entry.entry_kind == "finished" else "material"

    def destinations(self, task, inspection, stock, progress, quantity, kind):
        if kind == "scrap":
            return [{"entry_point_code": None, "target_item_code": stock.item_code,
                     "warehouse_codes": [code for code in self.bin_codes if warehouse_purpose(code) == "scrap"]}]
        if inspection and inspection.inspection_type == "freeze":
            return [{"entry_point_code": None, "target_item_code": stock.item_code,
                     "warehouse_codes": [FREEZE_WAREHOUSE]}] if FREEZE_WAREHOUSE in self.bin_codes else []
        route, context = self.route(task), self.context(task)
        if kind == "internal":
            options = []
            for candidate in context.tasks:
                if (candidate.department_code != task.department_code or candidate.node_code in progress.completed_operations
                        or (candidate.node_code, candidate.item_code) not in route.outgoing.get((task.node_code, stock.item_code), ())):
                    continue
                if task.node_code not in progress.completed_operations:
                    continue
                lanes = route.internal_transfer_lanes(task.node_code, stock.item_code, candidate.node_code, candidate.item_code)
                if lanes == (None,):
                    options.append({"task_id": candidate.id, "node_code": candidate.node_code,
                                    "item_code": candidate.item_code, "operation_node_code": candidate.operation_node_code})
            return options
        candidates = [context.entry_point_code] if context.item_kind == "part" else sorted(
            self.entries[task.product_code, task.finishing_code, task.version],
        )
        options = []
        for number in candidates:
            try:
                item_code, _, purpose = self.inbound(task, inspection, stock, progress, quantity, number)
            except DomainError as error:
                if error.code != "warehouse_qc_path_mismatch":
                    raise
                continue
            except DomainViolation as error:
                if error.code not in {"material_entry_mismatch", "inbound_source_mismatch"}:
                    raise
                continue
            options.append({"entry_point_code": number, "target_item_code": item_code,
                            "warehouse_codes": [code for code in self.bin_codes if warehouse_purpose(code) == purpose]})
        return options
