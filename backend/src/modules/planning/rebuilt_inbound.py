"""Whole qualified/scrap result movements, and adjacent production transfers."""

from collections import defaultdict
from dataclasses import replace

from domain import permissions as p
from domain.material_moves import FREEZE_WAREHOUSE, entering_production, require_warehouse_purpose
from modules.planning.rebuilt_document_stock import move_to_document
from sqlalchemy import and_, or_, select, tuple_
from modules.planning.rebuilt_record_scope import result_visibility
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine

from modules.errors import DomainError
from modules.planning.rebuilt_quality_materials import repair_scrap_credits, require_inbound_group
from modules.planning.rebuilt_material_queries import repair_scrap_sender
from modules.planning.persistence_rebuilt_execution import (
    Inspection,
    InspectionResult,
    OperationTask,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    Stock, StockSourceBalance, StockInOperation,
)
from modules.planning.rebuilt_execution_facts import (
    HeldSource, result_executions,
    execution_rows,
    sent_fact_values,
    found,
    live_sources,
    require_full_sources,
    stock_rows,
)
from modules.planning.rebuilt_material_facts import (
    MaterialSource, fifo_groups, handoff_source_results, reclaim_results,
    material_outcome,
    warehouse,
)
from modules.planning.rebuilt_operation_access import (
    require_assignment_access,
    require_inspection_access, require_task_access,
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
    if (permission == p.SCRAP_IN and actor.department_code == "assembly" and lines
            and all(line.inspection_result_no is None for line in lines)):
        p.require_grant(actor.permissions, permission)
        allowed = select(MaterialMoveLine.id).where(MaterialMoveLine.id.in_(line_ids), repair_scrap_sender(session, actor))
        if set(session.scalars(allowed)) != line_ids:
            raise DomainError("repair_scrap_denied", "无权办理该车间的旧件报废入库", status_code=403)
        return
    refs = handoff_source_results()
    pairs = session.execute(select(refs.c.move_line_id, refs.c.result_no, StockInOperation.department_code)
        .join_from(refs, MaterialMoveLine, MaterialMoveLine.id == refs.c.move_line_id)
        .join(StockInOperation, StockInOperation.id == MaterialMoveLine.source_stock_in_operation_id)
        .where(refs.c.move_line_id.in_(line_ids))).all()
    if {line_id for line_id, _, _ in pairs} != line_ids:
        raise DomainError("handoff_source_result_missing", "交接缺少实际加工及检验来源")
    qc = {number for _, number, department in pairs if department == "qc"}
    checked = set()
    for row in result_executions(session, sorted({number for _, number, _ in pairs})):
        _require_source_access(session, actor, row, row.result.no in qc, permission, checked)


def _require_source_access(session, actor, row, qc, permission, checked):
    if qc:
        if not row.inspection:
            raise DomainError("handoff_source_result_missing", "交接缺少实际检验来源")
        key = (permission, "qc", row.inspection.inspection_workshop_code)
        if key not in checked:
            require_inspection_access(session, actor, row.inspection, permission)
    elif row.inspection and row.inspection.inspection_type == "freeze" and permission == p.HANDOFF_CREATE:
        key = (permission, "reclaim", row.task.id)
        if key not in checked:
            require_task_access(session, actor, row.task, permission)
    else:
        if not row.assignment or row.assignment.task_id != row.task.id:
            raise DomainError("operation_assignment_task_mismatch", "派工单不属于此工序任务", status_code=409)
        key = (permission, row.task.id, row.assignment.process_code)
        if key not in checked:
            require_assignment_access(session, actor, row.task, row.assignment, permission)
    checked.add(key)


def _bound_results(session, bindings):
    rows = result_executions(session, (item.result_no for item in bindings))
    if any(row.binding != item for row, item in zip(rows, bindings, strict=True)):
        raise DomainError("material_result_changed", "本次检验关联已变化，请重试", status_code=409)
    return rows


def _new_handoff(session, journal, actor, kind, department, destination, sources, specs, *,
                 result_nos, target_task_id=None, warehouse_code=None, result_type=None):
    prefix = {"operation_transfer": "MOVE", "warehouse_in": "IN", "scrap_in": "SCRAP"}[kind]
    number = f"{prefix}-{journal.no}"
    journal.record("material_move", number)
    ids = reuse_stock_progress(session, specs)
    session.add(MaterialMove(no=number, **sent_fact_values(journal, actor), move_type=kind,
                                from_department_code=department,
                                to_department_code=destination))
    session.flush()
    grouped = {}
    for source, spec, result_no in zip(sources, specs, result_nos, strict=True):
        grouped.setdefault((source.balance.id, spec, result_no), []).append(source)
    groups = []
    for index, ((balance_id, spec, result_no), shares) in enumerate(grouped.items(), 1):
        line = MaterialMoveLine(
            move_no=number, line_no=index, stock_id=shares[0].balance.stock_id, target_stock_id=spec.stock_id,
            source_stock_in_operation_id=balance_id, target_task_id=target_task_id,
            target_warehouse_code=warehouse_code, target_progress_id=ids[spec],
            quantity=sum(share.quantity for share in shares), inspection_result_no=result_no, result_type=result_type,
        )
        session.add(line)
        groups.append((line, shares))
    session.flush()
    move_to_document(session, journal, groups)
    return material_outcome("material_move", number, sum(source.quantity for source in sources), "pending")


def repair_scrap_balance(session, actor, balance_id):
    if actor.actor_role != "production" or actor.department_code != "assembly":
        raise DomainError("repair_scrap_denied", "仅组装部可办理换下旧件的报废入库", status_code=403)
    p.require_grant(actor.permissions, p.SCRAP_IN)
    balance = found(session, StockInOperation, balance_id)
    require_task_access(session, actor, found(session, OperationTask, balance.task_id), p.SCRAP_IN)
    return balance


def _repair_scrap_sources(session, actor, balance_id):
    rows = session.execute(repair_scrap_credits(session, actor, [balance_id]).order_by(
        StockSourceBalance.source_ledger_line_id,
    )).all()
    if not rows:
        raise DomainError("repair_scrap_missing", "没有可入库的报废旧件，请刷新物料", status_code=409)
    return rows, sum(row.remaining_quantity for row in rows)


def repair_scrap_destinations(session, actor, balance_id, resolve):
    balance = repair_scrap_balance(session, actor, balance_id)
    _, quantity = _repair_scrap_sources(session, actor, balance_id)
    stock = found(session, Stock, balance.stock_id)
    return {"data": resolve(None, None, stock, None, quantity, "scrap")}


def create_repair_scrap_handoff(session, journal, actor, balance, payload):
    destination = warehouse(session, payload.warehouse_code)
    require_warehouse_purpose(destination.code, "scrap")
    rows, quantity = _repair_scrap_sources(session, actor, balance.id)
    if quantity != payload.repair_quantity:
        raise DomainError("repair_scrap_changed", f"当前可入库旧件为 {quantity} 件，请刷新物料", status_code=409)
    sources = [MaterialSource(row.source_ledger_line_id, row.remaining_quantity, "operation", balance) for row in rows]
    spec = read_stock_progress(session, [balance.progress_id])[balance.progress_id]
    return _new_handoff(
        session, journal, actor, "scrap_in", balance.department_code, destination.department_code,
        sources, [spec] * len(sources), warehouse_code=destination.code, result_nos=[None] * len(sources),
    )


def _inbound_sources(session, actor, bindings, kind):
    rows = _bound_results(session, bindings)
    claimed = set(session.scalars(select(MaterialMoveLine.inspection_result_no).where(
        MaterialMoveLine.inspection_result_no.in_([item.result_no for item in bindings]),
        MaterialMoveLine.result_type == kind,
    )))
    checked, keys = set(), {}
    for row in rows:
        inspection, result = row.inspection, row.result
        if inspection:
            if kind == "passed" and inspection.inspection_type not in {"main", "freeze"}:
                raise DomainError("warehouse_main_qc_required", "过程质检合格料须先退回生产部门")
            _require_source_access(session, actor, row, True, p.QC_IN if kind == "passed" else p.QC_SCRAP, checked)
        else:
            _require_source_access(session, actor, row, False, p.SCRAP_IN, checked)
            if kind != "scrap":
                raise DomainError("warehouse_qc_required", "合格入库前须先完成质检")
        if getattr(result, f"{kind}_quantity") <= 0 or result.no in claimed:
            raise DomainError("inbound_result_unavailable", "本次结果该类别为空或已发起交接", status_code=409)
        keys[result.no] = (result.created_ledger_no, inspection.qc_task_id if inspection else row.task.id, result.stock_id)

    line, source, balance = OperationLedgerLine, StockSourceBalance, StockInOperation
    query = select(line.ledger_no, source, balance).select_from(source).join(
        line, line.id == source.source_ledger_line_id,
    ).join(balance, balance.id == source.stock_in_operation_id).where(
        tuple_(line.ledger_no, balance.task_id, balance.stock_id).in_(list(keys.values())),
        balance.quality_status == kind, source.remaining_quantity > 0,
    ).execution_options(populate_existing=True)
    groups = defaultdict(list)
    for ledger, share, stock in session.execute(query):
        groups[ledger, stock.task_id, stock.stock_id].append(
            HeldSource(share.source_ledger_line_id, share.remaining_quantity, stock))
    for row in rows:
        sources = groups[keys[row.result.no]]
        require_full_sources(sources, getattr(row.result, f"{kind}_quantity"))
        yield row, sources


def create_inbound_handoff(session, journal, actor, binding, payload, inbound_policy, *, additional_bindings=()):
    kind = payload.result_type
    bindings = (binding, *additional_bindings)
    if additional_bindings:
        require_inbound_group(session, actor, kind, [item.result_no for item in bindings])
    origins = []
    for row, batch in _inbound_sources(session, actor, bindings, kind):
        department = "qc" if row.inspection else row.task.department_code
        origins.extend((source, row.task, row.inspection, row.result.no) for source in batch)
    origins.sort(key=lambda entry: entry[0].source_ledger_line_id)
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
            if spec.freeze_task_id is not None and destination.code != FREEZE_WAREHOUSE:
                raise DomainError("freeze_warehouse_required", "冻结转仓合格物料只能进入半成品仓")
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


def transfer_credits(session, actor, ids):
    source, line, result = StockSourceBalance, OperationLedgerLine, InspectionResult
    available = select(
        source.stock_in_operation_id.label("balance_id"), line.ledger_no, line.id.label("source_id"),
        source.remaining_quantity.label("quantity"),
    ).join(line, line.id == source.source_ledger_line_id).where(
        source.stock_in_operation_id.in_(ids), source.remaining_quantity > 0,
    ).cte()
    receipts = select(
        MaterialMove.received_ledger_no.label("ledger_no"), MaterialMoveLine.inspection_result_no.label("no"),
    ).join(MaterialMoveLine, MaterialMoveLine.move_no == MaterialMove.no).where(
        MaterialMove.received_ledger_no.in_(select(available.c.ledger_no)),
        MaterialMove.move_type == "return_transfer", MaterialMove.received_at.is_not(None),
        MaterialMoveLine.result_type == "passed",
    ).distinct().subquery()
    reclaimed = reclaim_results()
    balance = StockInOperation
    return select(available.c.balance_id, result.no.label("result_no"), available.c.quantity, available.c.source_id).select_from(
        available,
    ).join(balance, balance.id == available.c.balance_id).join(
        OperationTask, OperationTask.id == balance.task_id,
    ).join(Stock, Stock.id == balance.stock_id).outerjoin(
        receipts, receipts.c.ledger_no == available.c.ledger_no,
    ).outerjoin(reclaimed, reclaimed.c.source_id == available.c.source_id).join(result, or_(
        result.no == reclaimed.c.result_no,
        and_(result.inspection_no.is_(None), result.created_ledger_no == available.c.ledger_no),
        result.no == receipts.c.no,
    )).where(result.task_id == balance.task_id, result.stock_id == balance.stock_id,
             result_visibility(session, actor))


def internal_selection(session, actor, payload):
    balance = found(session, StockInOperation, payload.balance_id)
    task = found(session, OperationTask, balance.task_id)
    require_task_access(session, actor, task, p.HANDOFF_CREATE)
    if (balance.department_code != task.department_code or balance.work_status != "idle"
            or balance.quality_status != "passed" or balance.processing_worker_code or balance.inspection_worker_code):
        raise DomainError("transfer_source_not_ready", "只能移出本工序空闲合格物料")
    credits = transfer_credits(session, actor, [balance.id]).subquery()
    remaining = payload.quantity
    selected = []
    for row in session.execute(select(credits).order_by(credits.c.source_id)):
        take = min(remaining, row.quantity)
        selected.append((row.source_id, row.result_no, take))
        remaining -= take
        if not remaining:
            return tuple(selected)
    raise DomainError("transfer_quantity_insufficient", "可移料数量不足，请刷新", status_code=409)


def create_internal_handoff(session, journal, actor, bindings, payload, validate_transfer, selection):
    task = None
    checked = set()
    for row in _bound_results(session, bindings):
        task = row.task
        _require_source_access(session, actor, row, False, p.HANDOFF_CREATE, checked)
    target = found(session, OperationTask, payload.target_task_id)
    if not task or task.department_code != target.department_code:
        raise DomainError("transfer_department_mismatch", "此入口只办理同部门相邻生产工序")
    sources = fifo_groups(session, {0: (payload.balance_id, payload.quantity)}, "operation",
                          allowed_ids=[key for key, _, _ in selection])[0]
    balance = sources[0].balance
    if task.id != balance.task_id or [(s.source_ledger_line_id, s.quantity) for s in sources] != [
            (key, take) for key, _, take in selection]:
        raise DomainError("transfer_changed", "可移料数量已变化，请刷新", status_code=409)
    spec = read_stock_progress(session, [balance.progress_id])[balance.progress_id]
    validate_transfer(task, target, found(session, Stock, balance.stock_id), spec)
    # Only whole QC returns claim a result category.
    return _new_handoff(
        session, journal, actor, "operation_transfer", task.department_code, target.department_code,
        sources, [entering_production(spec)] * len(sources), target_task_id=target.id,
        result_nos=[None] * len(sources),
    )


def result_destination_options(session, actor, binding, kind, resolve):
    assignment, _, task = execution_rows(session, binding)
    result = found(session, InspectionResult, binding.result_no)
    inspection = found(session, Inspection, binding.inspection_no) if binding.inspection_no else None
    if kind == "internal":
        require_assignment_access(session, actor, task, assignment, p.HANDOFF_CREATE)
        balance = StockInOperation
        ids = select(balance.id).where(
            balance.task_id == task.id, balance.stock_id == result.stock_id,
            balance.department_code == task.department_code, balance.work_status == "idle",
            balance.quality_status == "passed", balance.processing_worker_code.is_(None),
            balance.inspection_worker_code.is_(None),
        )
        credits = transfer_credits(session, actor, ids).subquery()
        query = select(credits, balance).join_from(
            credits, balance, balance.id == credits.c.balance_id,
        ).where(credits.c.result_no == result.no)
        sources = [MaterialSource(row.source_id, row.quantity, "operation", row[-1])
                   for row in session.execute(query)]
    else:
        if inspection is not None:
            if kind == "passed" and inspection.inspection_type not in {"main", "freeze"}:
                raise DomainError("warehouse_main_qc_required", "过程质检合格料须先退回生产部门")
            require_inspection_access(session, actor, inspection, p.QC_IN if kind == "passed" else p.QC_SCRAP)
        else:
            require_assignment_access(session, actor, task, assignment, p.SCRAP_IN)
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
