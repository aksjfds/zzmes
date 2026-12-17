"""Process set, whole-execution and quality-progress rules without persistence."""

from dataclasses import dataclass, replace
from decimal import Decimal

from modules.errors import DomainError

from domain.material_posting import MAX_QUANTITY, require_quantity


@dataclass(frozen=True, slots=True)
class InspectionTarget:
    qc_task_id: int
    inspection_type: str
    qc_node_code: str
    workshop_code: str


def require_member(members, process_code, completed=()):
    if members and process_code not in members:
        raise DomainError("assignment_process_invalid", "请选择集合内的加工工艺")
    if process_code in completed or (not members and completed):
        raise DomainError("assignment_process_completed", "该份物料已完成加工，请勿重复派工", status_code=409)


def processing_complete(members, completed):
    return bool(completed) and set(members) <= set(completed)


def require_work_hours(pay_type, hours):
    if pay_type == "time":
        if (not isinstance(hours, Decimal) or not hours.is_finite() or hours < 0
                or hours > Decimal("99999999.9999") or hours != hours.quantize(Decimal("0.0001"))):
            raise DomainError("actual_work_hours_required", "计时工人须由生产文员填写有效实际加工时长")
    elif hours is not None:
        raise DomainError("actual_work_hours_not_applicable", "计件工人不填写实际加工时长")


def result_quantities(payload, quantity):
    counts = {kind: getattr(payload, f"{kind}_quantity") for kind in ("passed", "repair", "scrap", "lost")}
    for value in counts.values():
        require_quantity(value, zero=True)
    if sum(counts.values()) != quantity:
        raise DomainError("inspection_quantity_mismatch", "合格、返修、报废及遗失合计必须等于本张执行单数量")
    return counts


def allocate_results(sources, counts, selections):
    """Only one definite source can be inferred; mixed-source dispositions are explicit."""
    if not selections:
        if len(sources) != 1:
            raise DomainError("inspection_source_allocation_required", "多份来源须明确各来源的四项结果数量")
        source_id, quantity = next(iter(sources.items()))
        if sum(counts.values()) != quantity:
            raise DomainError("inspection_source_quantity_mismatch", "本单实际持料数量与执行数量不一致")
        return {source_id: dict(counts)}
    result = {}
    totals = dict.fromkeys(counts, 0)
    for selection in selections:
        source_id = selection.source_ledger_line_id
        if source_id in result or source_id not in sources:
            raise DomainError("inspection_source_invalid", "结果来源重复或不属于本张执行单")
        row = {kind: getattr(selection, f"{kind}_quantity") for kind in counts}
        for kind, value in row.items():
            require_quantity(value, zero=True)
            totals[kind] += value
        if sum(row.values()) != sources[source_id]:
            raise DomainError("inspection_source_quantity_mismatch", "每份来源的四项数量须等于该份实际持料")
        result[source_id] = row
    if result.keys() != sources.keys() or totals != counts:
        raise DomainError("inspection_allocation_mismatch", "来源分配须完整覆盖本单，分类合计与结果一致")
    return result


def passed_progress(spec, *, task_id, node_code, process_code, members, independent_qc=False,
                    qc_node_code=None, requires_main_qc=False):
    processes = set(spec.completed_processes)
    if not independent_qc:
        processes.add(process_code)
    complete = processing_complete(members, processes)
    operations = set(spec.completed_operations)
    if node_code is not None and (independent_qc or (complete and not requires_main_qc)):
        operations.add(node_code)
    if independent_qc and qc_node_code is not None:
        operations.add(qc_node_code)
    return replace(spec, process_task_id=task_id,
                   completed_operations=tuple(sorted(operations)),
                   completed_processes=tuple(sorted(processes)))


def expected_inputs(quantity, item_code, components):
    require_quantity(quantity)
    result = {child.item_code: child.usage_quantity for child in components} if components else {item_code: 1}
    if len(result) != len(components) and components:
        raise DomainError("assignment_bom_duplicate", "组装BOM存在重复直接组件")
    amounts = {code: quantity * usage for code, usage in result.items()}
    if any(not 1 <= value <= MAX_QUANTITY for value in amounts.values()):
        raise DomainError("assignment_quantity_overflow", "派工投入数量超出安全范围")
    return amounts
