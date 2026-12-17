"""Whole qualified/scrap result movements, and adjacent production transfers."""

from dataclasses import replace

from domain import permissions as p
from domain.material_moves import entering_production, require_warehouse_purpose
from domain.material_posting import PostingBatch, ReservationCreate
from sqlalchemy import select

from modules.errors import DomainError
from modules.planning.rebuilt_quality_materials import require_inbound_group
from modules.planning.rebuilt_document_feed import returned_quantity
from modules.planning.persistence_rebuilt_execution import (
    Inspection,
    InspectionResult,
    OperationTask,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    StockInOperation,
)
from modules.planning.rebuilt_execution_facts import (
    discover_execution,
    execution_rows,
    fact_values,
    found,
    live_sources,
    require_full_sources,
    stock_rows,
)
from modules.planning.rebuilt_material_facts import (
    handoff_source_results,
    material_outcome,
    warehouse,
)
from modules.planning.rebuilt_operation_access import (
    require_assignment_access,
    require_inspection_access,
)
from modules.planning.rebuilt_stock_progress import (
    StockIdentity,
    ensure_stock_identities,
    read_stock_progress,
    reuse_stock_progress,
)


def _existing_result_handoff(session, number, kind):
    return session.scalar(select(MaterialMoveLine.id).where(
        MaterialMoveLine.inspection_result_no == number, MaterialMoveLine.result_type == kind,
    ).limit(1)) is not None


def require_source_handoff_access(session, actor, lines, permission):
    line_ids = {line.id for line in lines}
    refs = handoff_source_results()
    pairs = session.execute(select(refs.c.move_line_id, refs.c.result_no).where(
        refs.c.move_line_id.in_(line_ids),
    )).all()
    results = {}
    for line_id, result_no in pairs:
        if line_id in results and results[line_id] != result_no:
            raise DomainError("handoff_source_result_ambiguous", "交接行出现多个不同检验来源，不能推定工艺归属")
        results[line_id] = result_no
    if results.keys() != line_ids:
        raise DomainError("handoff_source_result_missing", "交接缺少实际加工及检验来源")
    for result_no in sorted(set(results.values())):
        binding = discover_execution(session, result_no=result_no)
        assignment, _, task = execution_rows(session, binding)
        balances = tuple(session.scalars(select(StockInOperation).where(StockInOperation.id.in_(
            [line.source_stock_in_operation_id for line in lines if results[line.id] == result_no],
        ))))
        if any(balance.department_code == "qc" for balance in balances):
            inspection = found(session, Inspection, binding.inspection_no)
            require_inspection_access(session, actor, inspection, permission)
        else:
            require_assignment_access(session, actor, task, assignment, permission)


def _new_handoff(session, journal, actor, kind, department, destination, sources, specs, *,
                 result_nos, target_task_id=None, warehouse_code=None, result_type=None):
    prefix = {"operation_transfer": "MOVE", "warehouse_in": "IN", "scrap_in": "SCRAP"}[kind]
    number = f"{prefix}-{journal.no}"
    journal.record("material_move", number)
    ids = reuse_stock_progress(session, specs)
    session.add(MaterialMove(no=number, **fact_values(journal, actor), move_type=kind,
                                from_department_code=department,
                                to_department_code=destination))
    session.flush()
    lines = [MaterialMoveLine(
        move_no=number, line_no=index, stock_id=source.balance.stock_id, target_stock_id=spec.stock_id,
        source_stock_in_operation_id=source.balance.id, target_task_id=target_task_id,
        target_warehouse_code=warehouse_code, target_progress_id=ids[spec],
        quantity=source.quantity, inspection_result_no=result_no, result_type=result_type,
    ) for index, (source, spec, result_no) in enumerate(zip(sources, specs, result_nos, strict=True), 1)]
    session.add_all(lines)
    session.flush()
    journal.post(PostingBatch(reservations=tuple(
        ReservationCreate(line.id, source.source, source.quantity)
        for line, source in zip(lines, sources, strict=True)
    )))
    return material_outcome("material_move", number, sum(source.quantity for source in sources), "unsent")


def _inbound_sources(session, actor, binding, kind):
    assignment, _, task = execution_rows(session, binding)
    result = found(session, InspectionResult, binding.result_no)
    inspection = found(session, Inspection, binding.inspection_no) if binding.inspection_no else None
    if inspection is not None:
        if kind == "passed" and inspection.inspection_type != "main":
            raise DomainError("warehouse_main_qc_required", "过程质检合格料须先退回生产部门")
        require_inspection_access(session, actor, inspection, p.QC_GOOD if kind == "passed" else p.QC_SCRAP)
        source_task_id, department = inspection.qc_task_id, "qc"
    else:
        require_assignment_access(session, actor, task, assignment, p.HANDOFF_CREATE)
        source_task_id, department = task.id, task.department_code
        if kind != "scrap":
            raise DomainError("warehouse_qc_required", "合格入库前须先完成质检")
    quantity = getattr(result, f"{kind}_quantity")
    if quantity <= 0 or _existing_result_handoff(session, result.no, kind):
        raise DomainError("inbound_result_unavailable", "本次结果该类别为空或已发起交接", status_code=409)
    sources = live_sources(session, result.created_ledger_no, task_id=source_task_id,
                           stock_id=result.stock_id, quality_status=kind)
    require_full_sources(sources, quantity)
    return department, task, inspection, sources


def create_inbound_handoff(session, journal, actor, binding, payload, inbound_policy, *, additional_bindings=()):
    kind = payload.result_type
    bindings = (binding, *additional_bindings)
    if additional_bindings:
        require_inbound_group(session, actor, kind, [item.result_no for item in bindings])
    origins = []
    for item in bindings:
        department, task, inspection, batch = _inbound_sources(session, actor, item, kind)
        origins.extend((source, task, inspection, item.result_no) for source in batch)
    sources = [source for source, _, _, _ in origins]
    stocks = stock_rows(session, [source.balance.stock_id for source in sources])
    progresses = read_stock_progress(session, [source.balance.progress_id for source in sources])
    destination = warehouse(session, payload.warehouse_code)
    specs, identities, amounts = [], [], []
    for source, task, inspection, _ in origins:
        balance, stock = source.balance, stocks[source.balance.stock_id]
        if (balance.department_code != department or balance.processing_worker_code is not None
                or balance.inspection_worker_code is not None):
            raise DomainError("inbound_custodian_changed", "本次结果物料已不由原判定方完整保管", status_code=409)
        if kind == "scrap":
            if payload.entry_point_code is not None:
                raise DomainError("scrap_entry_not_applicable", "报废入库保留原进度，不另选合格入库点")
            require_warehouse_purpose(destination.code, "scrap")
            amounts.append((stock.item_code, progresses[balance.progress_id]))
        else:
            item_code, spec, purpose = inbound_policy(task, inspection, stock, progresses[balance.progress_id],
                                                      source.quantity, payload.entry_point_code)
            require_warehouse_purpose(destination.code, purpose)
            amounts.append((item_code, spec))
        identities.append(StockIdentity(stock.product_code, stock.version, stock.edition, amounts[-1][0]))
    target_ids = ensure_stock_identities(session, identities)
    for identity, (_, spec) in zip(identities, amounts, strict=True):
        specs.append(replace(spec, stock_id=target_ids[identity]))
    return _new_handoff(
        session, journal, actor, "scrap_in" if kind == "scrap" else "warehouse_in",
        department, destination.department_code, sources, specs, warehouse_code=destination.code,
        result_nos=[number for _, _, _, number in origins], result_type=kind,
    )


def _internal_sources(session, binding, task, result):
    inspection = found(session, Inspection, binding.inspection_no) if binding.inspection_no else None
    result_reference = result.no
    if inspection is not None:
        if inspection.qc_task_id != task.id:
            raise DomainError("transfer_warehouse_required", "主流程质检合格后须按路线入库")
        heads = tuple(session.scalars(select(MaterialMove).join(
            MaterialMoveLine, MaterialMoveLine.move_no == MaterialMove.no,
        ).where(MaterialMoveLine.inspection_result_no == result.no,
                MaterialMoveLine.result_type == "passed", MaterialMove.move_type == "passed_transfer",
                MaterialMove.received_at.is_not(None)).distinct()))
        if len(heads) != 1:
            raise DomainError("transfer_qc_return_required", "过程质检合格后须先由生产部门接收回料")
        sources = live_sources(session, heads[0].received_ledger_no, task_id=task.id,
                               stock_id=result.stock_id, quality_status="passed")
        # The first QC return already claims this result; the next movement retains its receipt lineage.
        result_reference = None
    else:
        if _existing_result_handoff(session, result.no, "passed"):
            raise DomainError("transfer_result_claimed", "本次合格料已发起交接", status_code=409)
        sources = live_sources(session, result.created_ledger_no, task_id=task.id,
                               stock_id=result.stock_id, quality_status="passed")
    expected = session.scalar(select(returned_quantity(result.no, "passed"))) if inspection else result.passed_quantity
    require_full_sources(sources, expected)
    return sources, result_reference


def create_internal_handoff(session, journal, actor, binding, payload, validate_transfer):
    assignment, _, task = execution_rows(session, binding)
    require_assignment_access(session, actor, task, assignment, p.HANDOFF_CREATE)
    result = found(session, InspectionResult, payload.result_no)
    if result.passed_quantity <= 0:
        raise DomainError("transfer_result_empty", "本次结果没有合格料")
    target = found(session, OperationTask, payload.target_task_id)
    if task.department_code != target.department_code:
        raise DomainError("transfer_department_mismatch", "此入口只办理同部门相邻生产工序")
    sources, result_reference = _internal_sources(session, binding, task, result)
    progresses = read_stock_progress(session, [source.balance.progress_id for source in sources])
    stocks = stock_rows(session, [source.balance.stock_id for source in sources])
    specs = []
    for source in sources:
        balance = source.balance
        if (balance.department_code != task.department_code or balance.work_status != "idle"
                or balance.processing_worker_code is not None or balance.inspection_worker_code is not None):
            raise DomainError("transfer_source_not_ready", "相邻任务移料须使用原生产方空闲、完成的整批合格料")
        spec = progresses[balance.progress_id]
        validate_transfer(task, target, stocks[balance.stock_id], spec)
        specs.append(entering_production(spec))
    return _new_handoff(
        session, journal, actor, "operation_transfer", task.department_code, target.department_code,
        sources, specs, target_task_id=target.id, result_nos=[result_reference] * len(sources),
        result_type="passed" if result_reference else None,
    )


def result_destination_options(session, actor, binding, kind, resolve):
    assignment, _, task = execution_rows(session, binding)
    result = found(session, InspectionResult, binding.result_no)
    inspection = found(session, Inspection, binding.inspection_no) if binding.inspection_no else None
    if kind == "internal":
        require_assignment_access(session, actor, task, assignment, p.HANDOFF_CREATE)
        sources, _ = _internal_sources(session, binding, task, result)
    else:
        if inspection is not None:
            if kind == "passed" and inspection.inspection_type != "main":
                raise DomainError("warehouse_main_qc_required", "过程质检合格料须先退回生产部门")
            require_inspection_access(session, actor, inspection, p.QC_GOOD if kind == "passed" else p.QC_SCRAP)
        else:
            require_assignment_access(session, actor, task, assignment, p.HANDOFF_CREATE)
            if kind != "scrap":
                raise DomainError("warehouse_qc_required", "合格入库前须先完成质检")
        if _existing_result_handoff(session, result.no, kind):
            raise DomainError("inbound_result_unavailable", "该类别已发起整单交接", status_code=409)
        sources = live_sources(session, result.created_ledger_no,
                               task_id=inspection.qc_task_id if inspection else task.id,
                               stock_id=result.stock_id, quality_status=kind)
        require_full_sources(sources, getattr(result, f"{kind}_quantity"))
    if not sources:
        return {"data": []}
    stocks = stock_rows(session, [source.balance.stock_id for source in sources])
    progress = read_stock_progress(session, [source.balance.progress_id for source in sources])
    choices = [resolve(task, inspection, stocks[source.balance.stock_id], progress[source.balance.progress_id],
                       source.quantity, kind) for source in sources]
    return {"data": [choice for choice in choices[0] if all(choice in other for other in choices[1:])]}
