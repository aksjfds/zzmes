"""Production step, whole-execution and quality-progress rules without persistence."""

from dataclasses import dataclass, replace
from decimal import Decimal

from modules.errors import DomainError

from domain.material_posting import MAX_QUANTITY, require_quantity


@dataclass(frozen=True, slots=True)
class ExecutionStep:
    step_no: int
    process_code: str
    department_code: str
    workshop_code: str


@dataclass(frozen=True, slots=True)
class InspectionTarget:
    qc_task_id: int
    qc_step_no: int | None
    qc_node_code: str
    workshop_code: str


def require_actual_route(steps, department_code):
    if [step.step_no for step in steps] != list(range(1, len(steps) + 1)):
        raise DomainError("execution_route_steps_invalid", "内部路线实际步骤不连续")
    previous_inspection = True
    for step in steps:
        inspection = step.department_code == "qc"
        if (inspection and previous_inspection) or (not inspection and step.department_code != department_code):
            raise DomainError("execution_route_scope_invalid", "内部路线实际工艺归属或QC顺序已变化")
        previous_inspection = inspection


def require_processing_step(steps, step_no, process_code):
    if not steps:
        if step_no is not None:
            raise DomainError("assignment_step_invalid", "未选内部路线时步骤号必须为空")
        return
    step = next((row for row in steps if row.step_no == step_no), None)
    if step is None or step.process_code != process_code or step.department_code == "qc":
        raise DomainError("assignment_step_invalid", "请选择内部路线中的实际加工步骤")


def require_prior_processes(steps, step_no, completed):
    required = {(step.step_no, step.process_code) for step in steps
                if step.step_no < step_no and step.department_code != "qc"} if step_no is not None else set()
    if not required <= set(completed):
        raise DomainError("assignment_progress_incomplete", "该份物料尚未完成前置工艺", status_code=409)
    if step_no is not None and any(number == step_no for number, _ in completed):
        raise DomainError("assignment_process_completed", "该份物料已合格完成本步骤，请按返修流程办理", status_code=409)


def next_step(steps, step_no):
    return next((step for step in steps if step.step_no == step_no + 1), None) if step_no is not None else None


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


def passed_progress(spec, *, task_id, node_code, process_code, step_no, steps, independent_qc=False,
                    qc_node_code=None, requires_main_qc=False):
    processes = set(spec.completed_processes)
    processes.add((step_no, process_code))
    required = {(step.step_no, step.process_code) for step in steps if step.department_code != "qc"}
    complete = not required or required <= processes
    operations = set(spec.completed_operations)
    if node_code is not None and (independent_qc or (complete and not requires_main_qc)):
        operations.add(node_code)
    if independent_qc and qc_node_code is not None:
        operations.add(qc_node_code)
    return replace(spec, process_task_id=None if independent_qc else task_id,
                   completed_operations=tuple(sorted(operations)),
                   completed_processes=() if independent_qc else tuple(sorted(processes, key=lambda x: (x[0] or 0, x[1]))))


def expected_inputs(quantity, item_code, components):
    require_quantity(quantity)
    result = {child.item_code: child.usage_quantity for child in components} if components else {item_code: 1}
    if len(result) != len(components) and components:
        raise DomainError("assignment_bom_duplicate", "组装BOM存在重复直接组件")
    amounts = {code: quantity * usage for code, usage in result.items()}
    if any(not 1 <= value <= MAX_QUANTITY for value in amounts.values()):
        raise DomainError("assignment_quantity_overflow", "派工投入数量超出安全范围")
    return amounts
