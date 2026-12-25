"""Ordered process route, whole-execution and quality-progress rules without persistence."""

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


def require_member(members, process_code, completed=None):
    if members and process_code not in members:
        raise DomainError("assignment_process_invalid", "请选择路线内的加工工艺")
    # Task-level checks run before material sources are loaded.
    if completed is None:
        return
    if process_code in completed or (not members and completed):
        raise DomainError("assignment_process_completed", "该份物料已完成加工，请勿重复派工", status_code=409)
    if members and process_code != next((code for code in members if code not in completed), None):
        raise DomainError("assignment_process_out_of_order", "请按工艺路线派工，前序工艺尚未合格", status_code=409)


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


def allocate_results(sources, counts):
    """Split aggregate counts for posting only. Credits are ordered by ledger line."""
    if sum(sources.values()) != sum(counts.values()):
        raise DomainError("inspection_source_quantity_mismatch", "实际持料数量与结果合计不符")
    remaining = counts.copy()
    result = {}
    for source_id, quantity in sorted(sources.items()):
        row = {}
        for kind in ("passed", "repair", "scrap", "lost"):
            take = min(quantity, remaining[kind])
            row[kind] = take
            remaining[kind] -= take
            quantity -= take
        result[source_id] = row
    return result


def passed_progress(spec, *, task_id, node_code, process_code, members, independent_qc=False,
                    qc_node_code=None, requires_main_qc=False):
    processes = set(spec.completed_processes)
    if process_code is not None:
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
