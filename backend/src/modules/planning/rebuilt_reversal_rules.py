"""Eligibility and document effects for reversing one sealed business operation."""

from collections import defaultdict

from domain import permissions as p
from domain.errors import DomainViolation
from sqlalchemy import select, tuple_, update

from modules.customer_orders.rebuilt_order_api import lock_order_reference, order_statuses
from modules.engineering.rebuilt_planning_api import process_set_members_projection
from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import (
    Assignment, Inspection, InspectionResult, OperationTask, ProcessingRecord, QualityAssignment, Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove, MaterialMoveLine, MaterialRequest, PurchaseReceipt, SalesShipment,
)
from modules.planning.rebuilt_execution_facts import discover_execution, execution_rows, found, quality_result_permission
from modules.planning.rebuilt_inbound import require_source_handoff_access
from modules.planning.rebuilt_manual_stock import manual_stock_bin
from modules.planning.rebuilt_ledger_feed import record_tasks
from modules.planning.rebuilt_material_facts import handoff_source_results, move_lines, require_warehouse_access, warehouse_stocks
from modules.planning.rebuilt_operation_access import (
    require_assignment_access, require_inspection_access, require_task_access,
)
from modules.planning.rebuilt_plan_queries import task_plan_statement
from modules.planning.rebuilt_shipments import require_sales_access, shipment_lines
from modules.planning.task_state_api import discover_task_references, lock_task_states


_CREATIONS = {
    "assignment_create": Assignment,
    "repair_create": Repair,
    "execution_complete": ProcessingRecord,
    "inspection_send": Inspection,
    "freeze_transfer": Inspection,
    "stamp_output": Inspection,
    "stamp_reinspect": Inspection,
    "quality_assignment_create": QualityAssignment,
    "direct_result_record": InspectionResult,
    "inspection_result_record": InspectionResult,
    "material_request_create": MaterialRequest,
    "material_move_requisition_create": MaterialMove,
    "material_move_internal_create": MaterialMove,
    "material_move_inbound_create": MaterialMove,
    "qc_direct_transfer_create": MaterialMove,
    "sales_shipment_create": SalesShipment,
}
_MILESTONES = {
    "inspection_receive": (Inspection, "received"),
    "qc_direct_transfer_receive": (MaterialMove, "received"),
    "material_move_receive": (MaterialMove, "received"),
    "sales_shipment_confirm": (SalesShipment, "confirmed"),
}


def _blocked(message):
    raise DomainError("reversal_blocked", message, status_code=409)


def _deny():
    raise DomainError("reversal_denied", "无权撤回此操作", status_code=403)


def _require_actor(actor, ledger):
    if not p.may_reverse(actor, ledger.actor_id):
        _deny()
    role = "business" if ledger.action_kind == "sales_shipment_create" else "production"
    if actor.actor_role != role or actor.department_code != ledger.department_code:
        _deny()


def _check_orders(session, numbers, lock):
    if lock:
        statuses = [lock_order_reference(session, no, exclusive=True).status for no in sorted(numbers)]
    else:
        statuses = order_statuses(session, numbers).values()
    if len(statuses) != len(numbers) or "closed" in statuses:
        _blocked("客户订单已结单或不存在，不能撤回")


def _page_plan_tasks(session, ledgers):
    # Read the authorized page in the active snapshot. Never reuse this for a locked reversal.
    keys = {(row.record_kind, row.record_no) for row in ledgers
            if row.record_kind != "sales_shipment" and row.action_kind not in {"manual_stock", "warehouse_transfer"}}
    if not keys:
        return {}
    links = record_tasks().c
    by_record = defaultdict(set)
    task_ids = set()
    for kind, number, task_id in session.execute(select(links.record_kind, links.record_no, links.task_id).where(
        tuple_(links.record_kind, links.record_no).in_(sorted(keys)),
    )):
        task_ids.add(task_id)
        by_record[kind, number].add(task_id)
    if not task_ids:
        return {}
    plans = session.execute(task_plan_statement(OperationTask.id).where(OperationTask.id.in_(task_ids))).all()
    statuses = order_statuses(session, {plan.order_no for plan in plans if plan.order_no})
    ready = {plan.id for plan in plans if plan.status == "published"
             and (not plan.order_no or statuses.get(plan.order_no, "closed") != "closed")}
    return {key: ids for key, ids in by_record.items() if ids <= ready}


def _check_plans(session, ledger, lock):
    links = record_tasks().c
    ids = set(session.scalars(select(links.task_id).where(
        links.record_kind == ledger.record_kind, links.record_no == ledger.record_no,
    )))
    if not ids:
        _blocked("未找到操作关联的工序任务")
    query = task_plan_statement(OperationTask.id).where(OperationTask.id.in_(ids))
    plans = session.execute(query).all()
    _check_orders(session, {row.order_no for row in plans if row.order_no}, lock)
    if lock:
        refs = discover_task_references(session, ids)
        lock_task_states(session, refs, allows_cleanup=True, write_task_ids=ids)
        plans = session.execute(query).all()
    if len(plans) != len(ids) or any(row.status != "published" for row in plans):
        _blocked("计划已完成或未发布，不能撤回")
    return ids


def _check_sales(session, actor, ledger, lock):
    head = found(session, SalesShipment, ledger.record_no)
    _check_orders(session, {head.order_no}, lock)
    if lock:
        head = session.get(SalesShipment, head.no, with_for_update=True, populate_existing=True)
        if head is None:
            _blocked("销售出库单已变化，请刷新")
    if head.dispatched_ledger_no and head.dispatched_ledger_no != head.confirmed_ledger_no:
        _blocked("销售出库单已单独登记发货，不能撤回")
    if ledger.action_kind == "sales_shipment_create":
        require_sales_access(actor, "sales:add")
        if head.confirmed_at:
            _blocked("请先撤回出库确认")
    else:
        ids = {line.stock_in_warehouse_id for line in shipment_lines(session, head.no)}
        for balance, _ in warehouse_stocks(session, ids).values():
            require_warehouse_access(session, actor, balance.warehouse_code, p.WAREHOUSE_SALE_CONFIRM)


def _check_result(session, number):
    refs = handoff_source_results()
    handoff = session.scalar(select(MaterialMoveLine.move_no).join(
        refs, refs.c.move_line_id == MaterialMoveLine.id,
    ).where(
        refs.c.result_no == number,
    ).limit(1))
    if handoff:
        _blocked(f"请先处理单据 {handoff}")
    repair = session.scalar(select(Repair.no).where(Repair.source_inspection_result_no == number).limit(1))
    if repair:
        _blocked(f"请先撤回返修单 {repair}")


def _completion_checks(session, numbers):
    if not numbers:
        return {}
    members = process_set_members_projection()
    query = select(ProcessingRecord.no, members.c.inspection_after).join_from(
        ProcessingRecord, Assignment, Assignment.no == ProcessingRecord.assignment_no,
    ).join(members, (members.c.process_set_id == Assignment.process_set_id)
           & (members.c.process_code == Assignment.process_code)).where(
        ProcessingRecord.no.in_(numbers), ProcessingRecord.repair_no.is_(None),
    )
    return dict(session.execute(query).all())


def _check_execution(session, actor, ledger, lock, completion_checks):
    kind = ledger.action_kind
    key = "result_no" if ledger.record_kind == "inspection_result" else ledger.record_kind + "_no"
    binding = discover_execution(session, **{key: ledger.record_no})
    assignment, repair, task = execution_rows(session, binding)
    if kind in {"quality_assignment_create", "inspection_result_record"}:
        inspection = found(session, Inspection, binding.inspection_no)
        permission = p.QC_ASSIGN
        if kind == "inspection_result_record":
            permission = quality_result_permission(session, binding)
        require_inspection_access(session, actor, inspection, permission)
    elif repair or assignment:
        send = p.REPAIR_RETURN if repair else p.GRIND_ISSUE
        if (kind == "inspection_send" and not repair
                and found(session, Inspection, binding.inspection_no).inspection_type == "main"):
            send = p.MAIN_INSPECTION
        record = p.REPAIR_RESULT if repair else p.GRIND_RESULT
        if kind == "execution_complete" and not repair and assignment.process_set_id is not None:
            if completion_checks is None:
                completion_checks = _completion_checks(session, {ledger.record_no})
            if ledger.record_no not in completion_checks:
                _blocked("未找到派工工艺的检验配置")
            check = completion_checks[ledger.record_no]
            p.require_grant(actor.permissions, {None: p.MAIN_INSPECTION, "self": record}.get(check, send))
        elif kind == "execution_complete":
            p.require_grant(actor.permissions, send, record)
        permission = {
            "assignment_create": p.GRIND_ASSIGN, "repair_create": p.REPAIR_ASSIGN,
            "inspection_send": send, "direct_result_record": record, "execution_complete": None,
        }[kind]
        require_assignment_access(session, actor, task, repair or assignment, permission)
    else:
        permission = {"stamp_output": p.STAMP_OUTPUT, "stamp_reinspect": p.STAMP_REINSPECT}.get(kind, p.MAIN_INSPECTION)
        if kind == "freeze_transfer":
            permission = p.FREEZE_TRANSFER
        require_task_access(session, actor, task, permission)
    if kind in {"assignment_create", "repair_create"} and binding.processing_record_no:
        _blocked(f"请先撤回加工结算 {binding.processing_record_no}")
    if kind == "execution_complete":
        if binding.inspection_no:
            _blocked(f"请先撤回送检单 {binding.inspection_no}")
        if binding.result_no:
            _blocked(f"请先撤回结果单 {binding.result_no}")
    if kind in {"inspection_send", "freeze_transfer", "stamp_output", "stamp_reinspect"} and found(session, Inspection, binding.inspection_no).received_at:
        _blocked(f"送检单 {binding.inspection_no} 已确认，请先撤回确认")
    if kind == "quality_assignment_create" and binding.result_no:
        _blocked(f"请先撤回质检结果 {binding.result_no}")
    if kind in {"inspection_result_record", "direct_result_record"}:
        _check_result(session, ledger.record_no)


def _check_direct(session, actor, head, action):
    binding = discover_execution(session, move_no=head.no)
    inspection = found(session, Inspection, binding.inspection_no)
    if action == "qc_direct_transfer_create":
        permission = p.RETURN_CREATE
        require_inspection_access(session, actor, inspection, permission)
    else:
        permission = p.RETURN_RECEIVE
        assignment, _, task = execution_rows(session, binding)
        if assignment:
            require_assignment_access(session, actor, task, assignment, permission)
        else:
            require_task_access(session, actor, task, permission)


def _check_handoff(session, actor, ledger):
    head = found(session, MaterialMove, ledger.record_no)
    action = ledger.action_kind
    receiving = action in {"material_move_receive", "qc_direct_transfer_receive"}
    if not receiving and head.received_at:
        _blocked("单据已确认，无法直接撤回开单")
    if head.move_type == "return_transfer":
        _check_direct(session, actor, head, action)
    elif receiving:
        permission = p.ORDINARY_RECEIVE[head.move_type]
        targets = dict.fromkeys((line.target_warehouse_code, line.target_task_id) for line in move_lines(session, head.no))
        for warehouse_code, task_id in targets:
            if warehouse_code:
                require_warehouse_access(session, actor, warehouse_code, permission)
            else:
                require_task_access(session, actor, found(session, OperationTask, task_id), permission)
    elif head.request_no:
        request = found(session, MaterialRequest, head.request_no)
        require_warehouse_access(session, actor, request.warehouse_code, p.REQUEST_TICKET)
    else:
        permission = p.SCRAP_IN if head.move_type == "scrap_in" else p.HANDOFF_CREATE
        if actor.department_code == "qc":
            permission = p.QC_SCRAP if head.move_type == "scrap_in" else p.QC_IN
        require_source_handoff_access(session, actor, move_lines(session, head.no), permission)


def validate_page_reversals(session, actor, ledgers):
    ledgers = [row for row in ledgers if row.action_kind in _CREATIONS or row.action_kind in _MILESTONES
               or row.action_kind in {"stamp_input", "purchase_receipt", "manual_stock", "warehouse_transfer"}]
    tasks = _page_plan_tasks(session, ledgers)
    checks = _completion_checks(session, {row.record_no for row in ledgers if row.action_kind == "execution_complete"})
    for ledger in ledgers:
        try:
            validate_reversal(session, actor, ledger, page_tasks=tasks, completion_checks=checks)
        except DomainError:
            continue
        yield ledger.no


def validate_reversal(session, actor, ledger, *, lock=False, page_tasks=None, completion_checks=None):
    kind = ledger.action_kind
    if kind == "document_send":
        _blocked("发出后请在物料交接中取消未接收的单据")
    if kind == "sales_shipment_dispatch":
        _blocked("发货登记不能撤回")
    if kind not in _CREATIONS and kind not in _MILESTONES and kind not in {"stamp_input", "purchase_receipt", "manual_stock", "warehouse_transfer"}:
        _blocked("此操作不支持撤回")
    _require_actor(actor, ledger)
    try:
        if ledger.record_kind == "sales_shipment":
            return _check_sales(session, actor, ledger, lock)
        if kind == "warehouse_transfer":
            if actor.department_code != "warehouse" or p.WAREHOUSE_TRANSFER not in actor.permissions:
                _deny()
            return
        if kind == "manual_stock":
            location = manual_stock_bin(session, ledger.record_no)
            require_warehouse_access(session, actor, location.code, p.WAREHOUSE_MANUAL)
            return
        if lock or page_tasks is None:
            ids = _check_plans(session, ledger, lock)
        else:
            ids = page_tasks.get((ledger.record_kind, ledger.record_no))
            if not ids:
                _blocked("计划或订单不允许撤回")
        if kind == "purchase_receipt":
            receipt = found(session, PurchaseReceipt, ledger.record_no)
            require_warehouse_access(session, actor, receipt.warehouse_code, p.PURCHASE_RECEIVE)
        elif kind == "stamp_input":
            require_task_access(session, actor, found(session, OperationTask, next(iter(ids))), p.STAMP_INPUT)
        elif kind == "material_request_create":
            request = found(session, MaterialRequest, ledger.record_no)
            require_task_access(session, actor, found(session, OperationTask, request.target_task_id), p.REQUEST_CREATE)
            handoff = session.scalar(select(MaterialMove.no).where(MaterialMove.request_no == request.no))
            if handoff:
                _blocked(f"请先处理单据 {handoff}")
        elif kind == "inspection_receive":
            binding = discover_execution(session, inspection_no=ledger.record_no)
            inspection = found(session, Inspection, ledger.record_no)
            require_inspection_access(session, actor, inspection, p.QC_RECEIVE)
            if binding.quality_assignment_no:
                _blocked(f"请先撤回派检单 {binding.quality_assignment_no}")
        elif ledger.record_kind == "material_move":
            _check_handoff(session, actor, ledger)
        else:
            _check_execution(session, actor, ledger, lock, completion_checks)
    except DomainViolation as error:
        raise DomainError(error.code, error.message, status_code=error.status_code) from error


def mark_reversed(session, ledger, reversal_no):
    kind = ledger.action_kind
    if kind in {"stamp_input", "purchase_receipt", "manual_stock", "warehouse_transfer"}:
        return
    if kind in _MILESTONES:
        model, prefix = _MILESTONES[kind]
        statement = update(model).where(
            model.no == ledger.record_no, getattr(model, prefix + "_ledger_no") == ledger.no,
        )
        fields = {prefix + suffix: None for suffix in ("_by", "_at", "_ledger_no")}
        if model is SalesShipment:
            fields.update(dispatched_by=None, dispatched_at=None, dispatched_ledger_no=None)
        if model is Inspection:
            fields["received_quantity"] = None
        statement = statement.values(fields)
    else:
        model = _CREATIONS[kind]
        if model is MaterialMove:
            numbers = select(MaterialMove.no).where(MaterialMove.created_ledger_no == ledger.no)
            session.execute(update(MaterialMoveLine).where(
                MaterialMoveLine.move_no.in_(numbers),
            ).values(reversed_by=reversal_no).execution_options(synchronize_session=False))
        _mark_created(session, model, ledger.no, reversal_no)
        return
    if session.execute(statement.execution_options(synchronize_session=False)).rowcount != 1:
        _blocked("业务单据已变化，请刷新")


def _mark_created(session, model, ledger_no, reversal_no):
    result = session.execute(update(model).where(
        model.created_ledger_no == ledger_no, model.reversed_by.is_(None),
    ).values(reversed_by=reversal_no).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        _blocked("原始单据已撤回或不存在")
