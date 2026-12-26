"""Rollback-only integration checks for the Z8739 development fixture.

docker exec -w /zzmes -e APP_ENV=development -e PYTHONPATH=backend/src app python -B tests/backend/test_operation_reversal.py
"""

import argparse
from dataclasses import replace
import os
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import func, select, text

from modules.planning.reports.department_reports import department_report_dataset
from modules.planning.handoffs.feed import document_headers, document_lines
from modules.planning.ledger.record_scope import document_scope
from modules.planning.plans.progress_facts import task_flow_quantities, task_metrics
from schemas.reports import DepartmentReportFilters
from modules.planning.common.todos import list_workbench_todos
from schemas.records import WorkbenchTodoEnvelope

from application.material_routing import MaterialPolicy
from application import materials as material_commands
from schemas.materials import InternalHandoffInput, QualityMaterialList
from application.workshop_routing import execution_configuration
from core.database import SessionLocal
from domain import permissions as p
from domain.errors import DomainViolation
from domain.operation_actor import OperationActor
from domain.production_scope import ProductionScope
from modules.identity.accounts import account_directory
from modules.customer_orders.order_api import lock_delivery_items, lock_open_order, lock_order_items
from modules.engineering.planning_api import read_published_design
from modules.errors import DomainError
from modules.planning import (
    accounting_api as accounting, execution_api as execution, material_api as materials, shipment_api as sales,
)
from modules.planning.ledger.operation_history import read_operation_detail
from modules.planning.execution.facts import HeldSource
from modules.planning.handoffs.receipts import receipt_batch
from schemas.operations import OperationDetail
from modules.planning.ledger.reversal import preview_reversal, reverse_operation
from modules.planning.execution.stamp_input import stamp_input_totals, stamp_output_totals
from core.schema_registry import registered_schema
from schemas.materials import (
    ReceiptInput, CreateMaterialRequestInput, MaterialDocumentEnvelope, MaterialDocumentListEnvelope, InboundHandoffInput, OutboundHandoffInput,
)
from schemas.progress import CurrentMaterialEnvelope
from modules.planning.plans.progress import list_current_materials
from schemas.shipments import ShipmentAction, ShipmentCreate
from schemas.workshop import (
    DirectResultInput, CreateAssignmentInput, CreateRepairInput, InspectionSendInput, MainInspectionInput, QualityAssignmentInput, QualityResultInput,
    StampInput, StampOutput,
)


def fixture_accounts(session):
    if "fixture_accounts" not in session.info:
        session.info["fixture_accounts"] = account_directory()["accounts"]
    return session.info["fixture_accounts"]


def actor(session, department, *grants, node=None):
    role = "business" if department is None else "production"
    candidates = (row for row in fixture_accounts(session)
                  if row["enabled"] and row["role"] == role and row["department_code"] == department
                  and (node is None or node in row["operation_node_codes"]))
    account = max(candidates, key=lambda row: (len(row["operation_node_codes"] or []),
                                               len(row["warehouse_codes"] or []), -row["id"]))
    scope = ProductionScope(department, account["operation_node_codes"], account["workshop_codes"],
                            account["warehouse_codes"]) if department else None
    return OperationActor(account["id"], role, scope, frozenset([
        p.LEDGER_VIEW, p.LEDGER_REVERSE, p.HISTORY_VIEW,
        p.HANDOFF_CANCEL, p.HANDOFF_CANCEL_INCOMING, p.DOCUMENT_MATERIAL, *grants,
    ]))


def stamp_peer(session, sender):
    peer_id = session.execute(text("""
        SELECT id FROM users WHERE department_code='stamp' AND enabled AND deleted_at IS NULL
        AND id <> :sender ORDER BY id LIMIT 1
    """), {"sender": sender.actor_id}).scalar_one()
    return OperationActor(peer_id, "production", "stamp", frozenset([p.HANDOFF_VIEW]))


def operate(session, who, kind, perform, request_id=None):
    request = accounting.OperationRequest(request_id or uuid4(), kind, who, {})
    result = accounting.run_operation(session, request, perform)
    session.flush()
    session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    session.execute(text("SET CONSTRAINTS ALL DEFERRED"))
    session.expire_all()
    return result


def undo(session, who, number, key=None):
    return operate(session, who, "operation_reverse", lambda journal: reverse_operation(
        session, journal, who, number, "开发库回滚验证",
    ), key)


def blocked(session, who, number):
    try:
        with session.begin_nested():
            undo(session, who, number)
    except DomainError as error:
        assert error.status_code in {403, 404, 409}, error.message
        return
    raise AssertionError(f"Unauthorized or dependent operation {number} was reversed")


def source(session, number):
    return session.execute(text("""
        SELECT s.* FROM stock_source_balance s JOIN operation_ledger_line l ON l.id=s.source_ledger_line_id
        WHERE l.ledger_no=:number AND l.quantity_delta>0
    """), {"number": number}).one()


def piece_worker(session, process):
    return session.execute(text("""
        SELECT w.code FROM worker w JOIN process p ON p.workshop_code=w.workshop_code
        WHERE p.code=:code AND w.enabled AND w.pay_type='piece' ORDER BY w.code LIMIT 1
    """), {"code": process}).scalar_one()


def cancel(session, who, number):
    return operate(session, who, "document_cancel", lambda journal: materials.cancel_document(
        session, journal, who, number, "取消验证",
    ))


def cannot_cancel(session, who, number):
    try:
        with session.begin_nested():
            cancel(session, who, number)
    except DomainError as error:
        assert error.status_code in {403, 409}
        return
    raise AssertionError("Document should not be cancellable")


def check_multiple_receipt_lines():
    sources = [HeldSource(i, count, SimpleNamespace(id=i)) for i, count in enumerate([4, 3, 5], 1)]
    targets = [source.ref for source in sources]
    def batch_for(rows):
        payload = ReceiptInput(lines=[{"line_no": i, "quantity": q} for i, q in rows], note="多行少收")
        return receipt_batch(payload, [1, 1, 2], sources, targets, [1, 2, 3])

    batch, total, _ = batch_for([(2, 0), (1, 5)])
    losses = [(line.receipt_item_id, line.receipt_lost_quantity) for line in batch.materials if line.receipt_item_id]
    assert total == 5 and losses == [(2, 2), (3, 5)]
    assert [line.quantity_delta for line in batch.materials] == [-4, 4, -3, 1, -5]
    for rows in [[(1, 7)], [(1, 7), (1, 5)], [(1, 8), (2, 4)]]:
        try:
            batch_for(rows)
        except DomainError as error:
            assert error.code in {"receipt_lines_invalid", "receipt_quantity_invalid"}
        else:
            raise AssertionError("Invalid receipt lines accepted")
    print("PASS multi-line and multi-source receipt, missing, duplicate and excess rows")


def receipt_input(quantity, note=None):
    return ReceiptInput(lines=[{"line_no": 1, "quantity": quantity}], note=note)


def receive(session, receiver, handoff, quantity=1, note=None):
    return operate(session, receiver, "material_move_receive", lambda journal: {
        **materials.receive_handoff(session, journal, receiver, handoff, receipt_input(quantity, note)), "ledger": journal.no,
    })["ledger"]


def check_ticket(session, who, number, state, *, sender=False):
    # Share the rollback transaction, but read historical documents like the handoff tab.
    with SessionLocal(bind=session.connection(), info={"ledger_history": True},
                      join_transaction_mode="create_savepoint") as history:
        history.execute(text("SET LOCAL search_path TO public"))
        detail = materials.read_material_document(history, who, number)
        row = MaterialDocumentEnvelope.model_validate(material_commands._document_actors(history, detail)).data
        assert row.state == state and row.lines
        if row.document_type == "inspection":
            assert row.no == number
            assert not history.scalar(text("SELECT EXISTS (SELECT FROM material_move WHERE no=:no)"), {"no": number})
            assert sum(line.quantity for line in row.lines) == history.scalar(
                text("SELECT quantity FROM inspection WHERE no=:no"), {"no": number},
            )
        assert row.can_cancel == (state == "pending")
        assert row.can_confirm == (state == "pending" and not sender)
        documents = materials.list_material_documents(
            history, who, page_number=1, before_no=None, limit=50, state=state, kind=row.document_type,
        )
        page = MaterialDocumentListEnvelope.model_validate(material_commands._document_actors(history, documents))
        assert row in page.data
        return row


def expect_rejected(session, command, *codes):
    try:
        with session.begin_nested():
            command()
    except DomainError as error:
        assert error.code in codes, error.code
        return
    raise AssertionError("Expected document action to be denied")


def check_send(session, sender, receiver, number):
    row = check_ticket(session, sender, number, "pending", sender=True)
    other = next(code for code in ("assembly", "machining", "warehouse")
                 if code not in {row.from_department_code, row.to_department_code})
    scanner = actor(session, other, p.HANDOFF_VIEW)

    def scan_elsewhere():
        return materials.read_material_document(session, scanner, number, scan=True)

    total = sum(line.quantity for line in row.lines)
    table = "inspection" if row.document_type == "inspection" else "material_move"
    assert session.scalar(text(f"""
        SELECT sent_at = created_at AND sent_by = created_by AND sent_ledger_no = created_ledger_no
        FROM {table} WHERE no=:number
    """), {"number": number})
    if row.document_type == "inspection":
        cannot_cancel(session, stamp_peer(session, sender), number)
    with session.begin_nested() as trial:
        cancel(session, sender, number)
        assert document_quantity(session, sender, number) == 0
        trial.rollback()
    assert document_quantity(session, sender, number, sent=True) == total
    assert document_quantity(session, receiver, number, sent=True) == total
    assert not session.scalar(text("""
        SELECT EXISTS (SELECT FROM operation_ledger h
                       WHERE h.action_kind='document_send' AND h.record_no=:number)
    """), {"number": number})
    assert check_ticket(session, receiver, number, "pending").sent_at is not None
    check_receipt_permissions(session, receiver, number)
    expect_rejected(session, lambda: materials.read_material_document(session, scanner, number), "document_missing")
    expect_rejected(session, scan_elsewhere, "scan_destination")
    assert materials.read_material_document(session, receiver, number, scan=True)["data"]["no"] == number


def warehouse_quantity(session, balance):
    return session.execute(text("""
        SELECT quantity FROM stock_in_warehouse WHERE id=:id
    """), {"id": balance}).scalar_one()


def check_receipt_permissions(session, who, number):
    row = materials.read_material_document(session, who, number)["data"]
    kind = row["document_type"]
    grants = {**p.ORDINARY_RECEIVE, "inspection": p.QC_RECEIVE, "return_transfer": p.RETURN_RECEIVE}
    assert row["can_confirm"] and row["can_cancel"]
    no_cancel = replace(who, permissions=who.permissions - {p.HANDOFF_CANCEL, p.HANDOFF_CANCEL_INCOMING})
    no_receive = replace(who, permissions=(who.permissions | frozenset(grants.values())) - {grants[kind]})
    for account, expected in ((no_cancel, (True, False)), (no_receive, (False, True))):
        data = materials.read_material_document(session, account, number)["data"]
        assert (data["can_confirm"], data["can_cancel"]) == expected, kind
    expect_rejected(session, lambda: cancel(session, no_cancel, number), "document_cancel_denied")
    with session.begin_nested() as trial:
        cancel(session, no_receive, number)
        trial.rollback()
    receipt = ReceiptInput(lines=[{"line_no": line["line_no"], "quantity": line["quantity"]} for line in row["lines"]])
    action, receive_fn = {
        "inspection": ("inspection_receive", execution.receive_inspection),
        "return_transfer": ("qc_direct_transfer_receive", execution.receive_result_transfer),
    }.get(kind, ("material_move_receive", materials.receive_handoff))

    target = execution.discover_execution(session, move_no=number) if kind == "return_transfer" else number

    def confirm(account):
        return operate(session, account, action, lambda journal: {
            **receive_fn(session, journal, account, target, receipt), "ledger": journal.no,
        })["ledger"]

    try:
        with session.begin_nested():
            confirm(no_receive)
    except (DomainError, DomainViolation) as error:
        assert error.status_code == 403, (kind, error.code)
    else:
        raise AssertionError(f"{kind} accepted a sibling receipt grant")
    with session.begin_nested() as trial:
        received = confirm(no_cancel)
        no_history = replace(who, permissions=who.permissions - {p.HISTORY_VIEW})
        expect_rejected(session, lambda: materials.read_material_document(session, no_history, number), "document_missing")
        head = materials.read_material_document(session, who, number)["data"]
        assert not head["can_cancel"] and not head["can_confirm"]
        no_reverse = replace(who, permissions=who.permissions - {p.LEDGER_REVERSE})
        expect_rejected(session, lambda: undo(session, no_reverse, received), "reversal_denied")
        trial.rollback()
    print("PASS receipt and cancellation isolation", kind)


def check_internal(session, balance_id, target_id):
    """Check issue, repeat, receipt rollback and cancellation between scoped workshops."""
    origin = session.execute(text("""
        SELECT b.department_code, b.quantity, t.operation_node_code FROM stock_in_operation b
        JOIN operation_task t ON t.id=b.task_id WHERE b.id=:id
    """), {"id": balance_id}).one()
    target = session.scalar(text("SELECT operation_node_code FROM operation_task WHERE id=:id"), {"id": target_id})
    sender = actor(session, origin.department_code, p.HANDOFF_VIEW, p.HANDOFF_CREATE, node=origin.operation_node_code)
    receiver = actor(session, origin.department_code, p.HANDOFF_VIEW, p.MOVE_RECEIVE, node=target)
    payload = InternalHandoffInput(balance_id=balance_id, quantity=1, target_task_id=target_id)
    policy = MaterialPolicy(session)

    def issue(who, key):
        def post(journal):
            selected = materials.internal_selection(session, who, payload)
            bindings = execution.discover_results(session, sorted({number for _, number, _ in selected}))
            return materials.create_internal_handoff(session, journal, who, bindings, payload, policy.transfer, selected)

        return operate(session, who, "material_move_internal_create", post, key)["data"]

    with session.begin_nested() as trial:
        restricted = replace(sender, permissions=sender.permissions - {p.HANDOFF_CREATE})
        try:
            issue(restricted, uuid4())
        except (DomainError, DomainViolation) as error:
            assert error.status_code == 403
        else:
            raise AssertionError("Missing transfer permission did not block issue")
        trial.rollback()
    for _ in range(2):
        key = uuid4()
        opened = issue(sender, key)
        assert opened["state"] == "pending" and issue(sender, key) == opened
        number = opened["record_no"]
        check_send(session, sender, receiver, number)
        undo(session, receiver, receive(session, receiver, number))
        cancel(session, receiver, number)
        assert session.scalar(text("SELECT quantity FROM stock_in_operation WHERE id=:id"),
                              {"id": balance_id}) == origin.quantity
    print("PASS internal issue permissions, idempotency, receipt rollback, cancellation and reissue")


def check_mixed_return(session, result_no):
    """Rollback fixture: one unclaimed process inspection with good and repair shares."""
    result = session.execute(text("""
        SELECT r.passed_quantity, r.repair_quantity, t.department_code, t.operation_node_code
        FROM inspection_result r JOIN inspection i ON i.no=r.inspection_no
        JOIN operation_task t ON t.id=i.task_id
        WHERE r.no=:no AND i.inspection_type='process' AND r.passed_quantity>0 AND r.repair_quantity>0
    """), {"no": result_no}).one()
    sender = actor(session, "qc", p.HANDOFF_VIEW, p.RETURN_CREATE)
    receiver = actor(session, result.department_code, p.HANDOFF_VIEW, p.RETURN_RECEIVE,
                     node=result.operation_node_code)
    binding = execution.discover_execution(session, result_no=result_no)

    def create():
        return operate(session, sender, "qc_direct_transfer_create", lambda journal:
            execution.create_result_transfer(session, journal, sender, binding))["record_no"]

    number = create()
    expect_rejected(session, create, "result_transfer_duplicate")
    check_send(session, sender, receiver, number)
    row = check_ticket(session, receiver, number, "pending")
    assert row.document_type == "return_transfer"
    assert {kind: sum(line.quantity for line in row.lines if line.result_type == kind)
            for kind in ("passed", "repair")} == {"passed": result.passed_quantity, "repair": result.repair_quantity}
    transfer = execution.discover_execution(session, move_no=number)

    def accept(lines, note=None):
        payload = ReceiptInput(lines=lines, note=note)
        return operate(session, receiver, "qc_direct_transfer_receive", lambda journal: {
            **execution.receive_result_transfer(session, journal, receiver, transfer, payload), "ledger": journal.no,
        })["ledger"]

    full = [{"line_no": line.line_no, "quantity": line.quantity} for line in row.lines]
    expect_rejected(session, lambda: accept(full[:1]), "receipt_lines_invalid")
    short = [dict(line, quantity=line["quantity"] - 1) if line["quantity"] > 1 else line for line in full]
    if short != full:
        expect_rejected(session, lambda: accept(short), "receipt_note_required")
    for lines in (short, full):
        receipt = accept(lines, "少收验证" if lines != full else None)
        confirmed = check_ticket(session, receiver, number, "confirmed")
        assert [line.received_quantity for line in confirmed.lines] == [line["quantity"] for line in lines]
        balances = session.execute(text("""
            SELECT b.quality_status, b.work_status, sum(l.quantity_delta)
            FROM operation_ledger_line l JOIN stock_in_operation b ON b.id=l.stock_in_operation_id
            WHERE l.ledger_no=:no GROUP BY 1,2
        """), {"no": receipt}).all()
        expected = {("passed", "idle"): 0, ("repair", "pending_repair"): 0}
        for item, amount in zip(row.lines, lines, strict=True):
            expected[(item.result_type, "idle" if item.result_type == "passed" else "pending_repair")] += amount["quantity"]
        assert {(kind, status): amount for kind, status, amount in balances} == expected
        cannot_cancel(session, receiver, number)
        undo(session, receiver, receipt)
        assert document_quantity(session, receiver, number) == result.passed_quantity + result.repair_quantity
    cancel(session, receiver, number)
    assert create() != number
    print("PASS mixed return, separate receipts, cancellation and reversal")


def check_pending_requisition(session, number):
    """Exercise a migrated warehouse issue and a fresh ticket for the same request."""
    row = session.execute(text("""
        SELECT m.request_no, m.to_department_code, m.sent_at, l.source_stock_in_warehouse_id AS balance,
               l.quantity, t.operation_node_code, w.warehouse_code
        FROM material_move m JOIN material_move_line l ON l.move_no=m.no
        JOIN operation_task t ON t.id=l.target_task_id
        JOIN stock_in_warehouse w ON w.id=l.source_stock_in_warehouse_id
        WHERE m.no=:number AND m.move_type='requisition' AND m.from_department_code='warehouse'
          AND m.received_at IS NULL AND m.reversed_by IS NULL
    """), {"number": number}).one()
    warehouse = actor(session, "warehouse", p.REQUEST_TICKET, p.HANDOFF_VIEW)
    receiver = actor(session, row.to_department_code, p.HANDOFF_VIEW, p.HANDOFF_RECEIVE,
                     node=row.operation_node_code)
    current = warehouse_quantity(session, row.balance)
    total = row.quantity

    def sources():
        return dict(session.execute(text("""
            SELECT source_ledger_line_id, remaining_quantity FROM stock_source_balance
            WHERE stock_in_warehouse_id=:balance
        """), {"balance": row.balance}).all())

    def restored_sources(ticket):
        cumulative = sources()
        assert sum(cumulative.values()) == current
        for source_id, part in session.execute(text("""
            SELECT i.source_ledger_line_id, i.quantity
            FROM stock_in_document_item i JOIN material_move_line l ON l.id=i.move_line_id
            WHERE l.move_no=:ticket
        """), {"ticket": ticket}):
            cumulative[source_id] += part
        assert sum(cumulative.values()) == current + total
        return cumulative

    expected = restored_sources(number)
    assert document_quantity(session, warehouse, number, sent=row.sent_at is not None) == total
    cancel(session, warehouse, number)
    assert document_quantity(session, warehouse, number) == 0
    assert warehouse_quantity(session, row.balance) == current + total
    restored = sources()
    assert restored == expected
    policy = MaterialPolicy(session, bin_codes=(row.warehouse_code,))

    def create():
        return operate(session, warehouse, "material_move_requisition_create", lambda journal:
            materials.create_outbound_handoff(session, journal, warehouse,
                OutboundHandoffInput(request_no=row.request_no), policy))["data"]["record_no"]

    with session.begin_nested() as trial:
        draft = create()
        assert document_quantity(session, warehouse, draft, sent=True) == total
        assert warehouse_quantity(session, row.balance) == current
        cancel(session, warehouse, draft)
        assert sources() == restored
        assert warehouse_quantity(session, row.balance) == current + total
        trial.rollback()
    ticket = create()
    debited = sources()
    assert restored_sources(ticket) == restored
    assert warehouse_quantity(session, row.balance) == current
    expect_rejected(session, create, "request_already_ticketed")
    check_send(session, warehouse, receiver, ticket)
    assert sources() == debited and warehouse_quantity(session, row.balance) == current
    for actual in sorted({total, max(1, total - 1)}):
        receipt = receive(session, receiver, ticket, actual, "少收验证" if actual != total else None)
        assert warehouse_quantity(session, row.balance) == current and sources() == debited
        assert document_quantity(session, receiver, ticket) == 0
        assert session.execute(text("""
            SELECT COALESCE(sum(quantity_delta) FILTER (WHERE stock_in_operation_id IS NOT NULL), 0),
                   sum(receipt_lost_quantity)
            FROM operation_ledger_line WHERE ledger_no=:receipt
        """), {"receipt": receipt}).one() == (actual, total - actual)
        cannot_cancel(session, receiver, ticket)
        undo(session, receiver, receipt)
        assert document_quantity(session, receiver, ticket, sent=True) == total
        assert warehouse_quantity(session, row.balance) == current and sources() == debited
    cancel(session, receiver, ticket)
    assert warehouse_quantity(session, row.balance) == current + total and sources() == restored
    assert document_quantity(session, warehouse, ticket) == 0
    print("PASS migrated and new warehouse issues, send, receive, undo and cancellation", number, total)


def check_requisition(session, warehouse, policy, intake, target):
    credit = source(session, intake)
    original = warehouse_quantity(session, credit.stock_in_warehouse_id)
    receiver = actor(session, "machining", p.HANDOFF_VIEW, p.REQUEST_CREATE, p.HANDOFF_RECEIVE)
    viewer = actor(session, "warehouse")
    blocked(session, viewer, intake)
    request = CreateMaterialRequestInput(warehouse_code="WH-01", target_task_id=target, items=[{
        "stock_in_warehouse_id": credit.stock_in_warehouse_id, "quantity": 1,
    }])
    opened = operate(session, receiver, "material_request_create", lambda journal: {
        **materials.create_material_request(session, journal, receiver, request, policy), "ledger": journal.no,
    })
    assert preview_reversal(session, receiver, opened["ledger"])["quantity"] == 1
    request_no = opened["data"]["record_no"]
    payload = OutboundHandoffInput(request_no=request_no)
    for _ in range(2):
        ticket = operate(session, warehouse, "material_move_requisition_create", lambda journal: {
            **materials.create_outbound_handoff(session, journal, warehouse, payload, policy),
            "ledger": journal.no,
        })
        assert preview_reversal(session, warehouse, ticket["ledger"])["quantity"] == 1
        handoff = ticket["data"]["record_no"]
        assert warehouse_quantity(session, credit.stock_in_warehouse_id) == original - 1
        check_send(session, warehouse, receiver, handoff)
        check_ticket(session, warehouse, handoff, "pending", sender=True)
        check_ticket(session, receiver, handoff, "pending")
        blocked(session, viewer, ticket["ledger"])
        blocked(session, receiver, opened["ledger"])
        blocked(session, warehouse, intake)
        for _ in range(2):
            assert warehouse_quantity(session, credit.stock_in_warehouse_id) == original - 1
            assert document_quantity(session, receiver, handoff, sent=True) == 1
            received = receive(session, receiver, handoff)
            assert document_quantity(session, receiver, handoff) == 0
            assert warehouse_quantity(session, credit.stock_in_warehouse_id) == original - 1
            cannot_cancel(session, receiver, handoff)
            blocked(session, warehouse, ticket["ledger"])
            undo(session, receiver, received)
            assert warehouse_quantity(session, credit.stock_in_warehouse_id) == original - 1
            assert document_quantity(session, receiver, handoff, sent=True) == 1
        cancel(session, receiver, handoff)
        check_ticket(session, warehouse, handoff, "cancelled")
        assert warehouse_quantity(session, credit.stock_in_warehouse_id) == original
        assert source(session, intake).remaining_quantity == credit.remaining_quantity
    undo(session, receiver, opened["ledger"])
    print("PASS requisition, repeated creation, confirmation, cancellation, authorization and physical stock restoration")


def check_inbound(session, qc, binding, config):
    warehouse = actor(session, "warehouse", p.STOCK_RECEIVE, p.REQUEST_TICKET, p.HANDOFF_VIEW)
    policy = MaterialPolicy(session, bin_codes=("WH-01",))
    destination, = materials.result_destination_options(session, qc, binding, "passed", policy.destinations)["data"]
    payload = InboundHandoffInput(result_no=binding.result_no, result_type="passed", warehouse_code="WH-01",
                                 entry_point_code=destination["entry_point_code"])
    inbound = operate(session, qc, "material_move_inbound_create", lambda journal: {
        **materials.create_inbound_handoff(session, journal, qc, binding, payload, policy.inbound),
        "ledger": journal.no,
    })
    handoff = inbound["data"]["record_no"]
    check_send(session, qc, warehouse, handoff)
    pending = check_ticket(session, qc, handoff, "pending", sender=True)
    actual = pending.lines[0].quantity - 1
    received = receive(session, warehouse, handoff, actual, "入库少一件")
    confirmed = check_ticket(session, actor(session, "warehouse", p.HANDOFF_VIEW), handoff, "confirmed")
    assert confirmed.receipt_note == "入库少一件" and confirmed.lines[0].received_quantity == actual
    assert source(session, received).remaining_quantity == actual
    target, = [task.id for task in policy.context(config.task).tasks if task.operation_node_code == "OP-CNC"]
    check_requisition(session, warehouse, policy, received, target)
    undo(session, warehouse, received)
    cancel(session, qc, handoff)
    print("PASS QC inbound, pending documents and warehouse stock restoration")


def check_qc(session, stamp, qc, binding, config, receipt):
    person = session.execute(text("""
        SELECT w.code, w.workshop_code FROM worker w
        JOIN inspection i ON i.inspection_workshop_code=w.workshop_code
        WHERE i.no=:no AND w.enabled AND w.pay_type='piece'
        ORDER BY w.code LIMIT 1
    """), {"no": binding.inspection_no}).one()
    inspectors = [
        OperationActor(row["id"], "production",
                       ProductionScope("qc", row["operation_node_codes"], row["workshop_codes"]),
                       frozenset(row["permissions"]))
        for row in fixture_accounts(session)
        if row["enabled"] and len(row["operation_node_codes"] or []) == 1 and row["department_code"] == "qc"
    ]
    operator = next(c for c in inspectors if person.workshop_code in c.scope.workshop_codes)
    other = next(c for c in inspectors if person.workshop_code not in c.scope.workshop_codes)
    assert all({p.QC_INSPECT, p.QC_REINSPECT} <= c.permissions for c in (operator, other))
    job = operate(session, qc, "quality_assignment_create", lambda journal: {
        **execution.assign_inspection(session, journal, qc, binding,
                                      QualityAssignmentInput(inspector_worker_code=person.code)),
        "ledger": journal.no,
    })
    blocked(session, qc, receipt["ledger"])
    assigned = execution.discover_execution(session, quality_assignment_no=job["record_no"])
    assert job["quantity"] == receipt["quantity"]
    counts = QualityResultInput(passed_quantity=job["quantity"] - 2, repair_quantity=2, scrap_quantity=0, lost_quantity=0)

    def record(who):
        return operate(session, who, "inspection_result_record", lambda journal: {
            **execution.record_quality_result(session, journal, who, assigned, config, counts), "ledger": journal.no,
        })

    for who in (other, operator, qc):
        todos = list_workbench_todos(session, who, record_kind="quality_assignment")["data"]
        assert any(row["record_no"] == job["record_no"] for row in todos) == (who != other)
    try:
        with session.begin_nested():
            record(other)
    except DomainError as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("Cross-workshop inspection was accepted")
    with session.begin_nested() as trial:
        record(qc)
        trial.rollback()
    result = record(operator)
    assert session.execute(text("""
        SELECT r.created_by, q.inspector_worker_code FROM inspection_result r
        JOIN quality_assignment q ON q.no=r.quality_assignment_no WHERE r.no=:no
    """), {"no": result["record_no"]}).one() == (operator.actor_id, person.code)
    blocked(session, qc, job["ledger"])
    inspected = execution.discover_execution(session, result_no=result["record_no"])
    check_inbound(session, qc, inspected, config)
    transfer = operate(session, operator, "qc_direct_transfer_create", lambda journal: {
        **execution.create_result_transfer(session, journal, operator, inspected), "ledger": journal.no,
    })
    blocked(session, operator, result["ledger"])
    check_send(session, qc, stamp, transfer["record_no"])
    check_ticket(session, qc, transfer["record_no"], "pending", sender=True)
    check_ticket(session, stamp, transfer["record_no"], "pending")
    returned = execution.discover_execution(session, move_no=transfer["record_no"])
    received = operate(session, stamp, "qc_direct_transfer_receive", lambda journal: {
        **execution.receive_result_transfer(session, journal, stamp, returned, receipt_input(1, "返修少收")), "ledger": journal.no,
    })
    credit = source(session, received["ledger"])
    assert credit.remaining_quantity == 1
    transfers = execution.list_result_transfers(session, qc, state="received")
    assert any(item["no"] == transfer["record_no"] and item["quantity"] == 1 for item in transfers["data"])
    process, = config.members
    worker = piece_worker(session, process)
    repair_input = CreateRepairInput(process_code=process, worker_code=worker, quantity=credit.remaining_quantity)
    repair = operate(session, stamp, "repair_create", lambda journal: {
        **execution.create_repair(session, journal, stamp, inspected, config, repair_input), "ledger": journal.no,
    })
    blocked(session, stamp, received["ledger"])
    undo(session, stamp, repair["ledger"])
    undo(session, stamp, received["ledger"])
    undo(session, qc, transfer["ledger"])
    undo(session, operator, result["ledger"])
    undo(session, qc, job["ledger"])
    print("PASS QC assignment, scoped result entry and piecework, repair transfer, receipt and repair")


def document_quantity(session, who, number, *, sent=None):
    page = CurrentMaterialEnvelope.model_validate(list_current_materials(
        session, who, location_type="document", limit=200,
    ))
    rows = [row for row in page.data if row.document_no == number]
    if sent is not None:
        assert rows and all(row.document_sent == sent for row in rows)
    return sum(row.quantity for row in rows)


def inspection_issued(session, stamp, number):
    head, line = document_headers().c, document_lines().c
    return session.scalar(select(func.sum(line.quantity)).join_from(
        line.move_no.table, head.no.table, line.move_no == head.no,
    ).where(head.no == number, head.received_at.is_not(None), head.from_department_code == "stamp",
            document_scope(session, stamp, head, side="sender"))) or 0


def inspect_batch(session, stamp, qc, config, payload):
    ticket = operate(session, stamp, "inspection_send", lambda journal:
        execution.send_main_inspection(session, journal, stamp, config, payload))["record_no"]
    operate(session, qc, "inspection_receive", lambda journal:
        execution.receive_inspection(session, journal, qc, ticket, receipt_input(payload.quantity)))
    binding = execution.discover_execution(session, inspection_no=ticket)
    worker = session.scalar(text("""
        SELECT w.code FROM worker w JOIN inspection i ON i.inspection_workshop_code=w.workshop_code
        WHERE i.no=:no AND w.enabled AND w.pay_type='piece' ORDER BY w.code LIMIT 1
    """), {"no": ticket})
    job = operate(session, qc, "quality_assignment_create", lambda journal:
        execution.assign_inspection(session, journal, qc, binding, QualityAssignmentInput(inspector_worker_code=worker)))
    assigned = execution.discover_execution(session, quality_assignment_no=job["record_no"])
    counts = QualityResultInput(passed_quantity=payload.quantity - 1, scrap_quantity=1, repair_quantity=0, lost_quantity=0)
    return operate(session, qc, "inspection_result_record", lambda journal:
        execution.record_quality_result(session, journal, qc, assigned, config, counts))["record_no"]


def check_grouped_inbound(session, stamp, qc, config, task_id, balance_id):
    target = next(option for option in config.inspection_targets if option.inspection_type == "main")
    numbers = [inspect_batch(session, stamp, qc, config, MainInspectionInput(
        task_id=task_id, qc_task_id=target.qc_task_id, balance_id=balance_id, quantity=count,
    )) for count in (5, 7)]

    def pending():
        page = QualityMaterialList.model_validate(materials.list_quality_materials(session, qc, page_number=1))
        return {row.result_type: row.quantity for row in page.data if set(row.result_nos) == set(numbers)}

    def in_transaction(key, who, action, payload, envelope, perform):
        return operate(session, who, action, lambda journal: perform(session, journal), key)

    binding = execution.discover_execution(session, result_no=numbers[0])
    policy = MaterialPolicy(session, bin_codes=("WH-01",))
    destination, = materials.result_destination_options(session, qc, binding, "passed", policy.destinations)["data"]
    expected = {"passed": 10, "scrap": 2}
    assert pending() == expected
    for kind, warehouse, entry in (("passed", "WH-01", destination["entry_point_code"]), ("scrap", "WH-06", None)):
        payload = InboundHandoffInput(result_no=numbers[0], additional_result_nos=numbers[1:],
                                     result_type=kind, warehouse_code=warehouse, entry_point_code=entry)
        with patch.object(material_commands, "execute_operation", in_transaction):
            def create():
                return material_commands.create_inbound(payload, request_id=uuid4(), actor=qc)["data"]["record_no"]

            number = create()
            assert pending() == {key: qty for key, qty in expected.items() if key != kind}
            expect_rejected(session, create, "inbound_group_changed")
        lines = session.execute(text("""
            SELECT inspection_result_no, quantity FROM material_move_line WHERE move_no=:no
        """), {"no": number}).all()
        assert set(dict(lines)) == set(numbers) and sum(line.quantity for line in lines) == expected[kind]
        receiver = actor(session, "warehouse", p.HANDOFF_VIEW, p.STOCK_RECEIVE, p.SCRAP_RECEIVE)
        with session.begin_nested() as trial:
            check_send(session, qc, receiver, number)
            row = check_ticket(session, receiver, number, "pending")
            receipt = ReceiptInput(lines=[{"line_no": line.line_no, "quantity": line.quantity} for line in row.lines])
            operate(session, receiver, "material_move_receive", lambda journal:
                materials.receive_handoff(session, journal, receiver, number, receipt))
            confirmed = check_ticket(session, receiver, number, "confirmed")
            assert sum(line.received_quantity for line in confirmed.lines) == expected[kind]
            assert kind not in pending()
            trial.rollback()
        cancel(session, qc, number)
        assert pending() == expected
    print("PASS grouped QC inbound, per-result tracking, duplicate rejection and cancellation")


def check_existing_chain(session, stamp, qc, task_id):
    # The local fixture has fully used its input allowance. Restore it inside this transaction.
    inspection = session.execute(text("""
        SELECT i.no, i.created_ledger_no, i.received_ledger_no, q.created_ledger_no AS assignment_ledger
        FROM inspection i LEFT JOIN quality_assignment q ON q.inspection_no=i.no
        WHERE i.task_id=:task AND i.inspection_type='main'
    """), {"task": task_id}).one()
    for ledger in session.scalars(text("""
        SELECT DISTINCT m.created_ledger_no FROM material_move m
        JOIN material_move_line l ON l.move_no=m.no JOIN inspection_result r ON r.no=l.inspection_result_no
        WHERE r.inspection_no=:no
    """), {"no": inspection.no}).all():
        undo(session, qc, ledger)
    result = session.scalar(text("SELECT created_ledger_no FROM inspection_result WHERE inspection_no=:no"),
                            {"no": inspection.no})
    if result:
        undo(session, qc, result)
    if inspection.assignment_ledger:
        undo(session, qc, inspection.assignment_ledger)
    if inspection.received_ledger_no:
        undo(session, qc, inspection.received_ledger_no)
    binding = execution.discover_execution(session, inspection_no=inspection.no)
    config = execution_configuration(session, task_id)
    expected_stock = document_quantity(session, stamp, inspection.no, sent=True)
    assert expected_stock > 0
    row = check_ticket(session, stamp, binding.inspection_no, "pending", sender=True)
    assert row.no == inspection.no and row.inspection_type == "main"
    assert binding.move_no is None
    assert inspection_issued(session, stamp, inspection.no) == 0
    check_ticket(session, qc, binding.inspection_no, "pending")
    assert document_quantity(session, stamp, row.no) == document_quantity(session, qc, row.no) == expected_stock
    cannot_cancel(session, stamp_peer(session, stamp), row.no)
    cannot_cancel(session, actor(session, "warehouse", p.HANDOFF_VIEW), row.no)
    with session.begin_nested() as attempt:
        cancel(session, qc, inspection.no)
        check_ticket(session, stamp, inspection.no, "cancelled")
        assert document_quantity(session, qc, inspection.no) == 0
        assert inspection_issued(session, stamp, inspection.no) == 0
        attempt.rollback()
    session.expire_all()
    expected = row.lines[0].quantity

    def accept(count, note=None, key=None):
        return operate(session, qc, "inspection_receive", lambda journal: {
            **execution.receive_inspection(session, journal, qc, binding.inspection_no, receipt_input(count, note)),
            "ledger": journal.no,
        }, key)

    for count, note in [(expected + 1, None), (0, "零收"), (expected - 1, "  ")]:
        try:
            with session.begin_nested():
                accept(count, note)
        except DomainError as error:
            assert error.code in {"receipt_quantity_invalid", "receipt_note_required"}
        else:
            raise AssertionError("Invalid receipt accepted")
    with session.begin_nested() as attempt:
        assert accept(expected)["quantity"] == expected
        attempt.rollback()
    session.expire_all()
    key = uuid4()
    receipt = accept(expected - 3, "少收三件", key)
    assert accept(expected - 3, "少收三件", key) == receipt
    assert receipt["quantity"] == expected - 3
    metrics = task_metrics(session, binding.task_ids)
    assert metrics[task_id]["inspection_received_quantity"] == expected - 3
    todo_actor = actor(session, "qc", p.QC_ASSIGN, p.TODO_VIEW, p.QC_HISTORY)
    todos = WorkbenchTodoEnvelope.model_validate(list_workbench_todos(session, todo_actor))
    assert any(t.record_no == inspection.no and t.quantity == expected - 3 for t in todos.data)
    reader = replace(qc, permissions=qc.permissions | {p.REPORT_PERMISSIONS["quality"][0]})
    report = department_report_dataset(session, reader, "qc", DepartmentReportFilters(report_type="quality"))
    entry, = [r for r in session.execute(report.query) if r.inspection_no == inspection.no]
    assert entry.lost == 3 and entry.received == expected - 3
    detail = OperationDetail.model_validate(read_operation_detail(session, qc, receipt["ledger"])["data"])
    assert detail.receipt_note == "少收三件" and sum(line.receipt_lost_quantity for line in detail.lines) == 3
    assert sum(line.quantity_delta for line in detail.lines) == -3
    assert session.scalar(text("SELECT sum(receipt_lost_quantity) FROM operation_ledger_line WHERE ledger_no=:no"),
                          {"no": receipt["ledger"]}) == 3
    assert document_quantity(session, stamp, inspection.no) == 0
    blocked(session, stamp, inspection.created_ledger_no)
    confirmed = check_ticket(session, qc, binding.inspection_no, "confirmed")
    assert confirmed.receipt_note == "少收三件" and confirmed.lines[0].received_quantity == expected - 3
    assert document_quantity(session, qc, inspection.no) == 0
    assert inspection_issued(session, stamp, inspection.no) == sum(line.quantity for line in row.lines)
    flows = task_flow_quantities(session, binding.task_ids)
    assert sum(item["accepted_output_quantity"] for item in flows[task_id]) == expected - 3
    assert sum(item["issued_quantity"] for item in flows[task_id]) == sum(line.quantity for line in row.lines)
    cannot_cancel(session, stamp, inspection.no)
    cannot_cancel(session, qc, inspection.no)
    check_qc(session, stamp, qc, binding, config, receipt)
    undo(session, qc, receipt["ledger"])
    assert inspection_issued(session, stamp, inspection.no) == 0
    pending = check_ticket(session, qc, inspection.no, "pending")
    assert pending.receipt_note is None and pending.lines[0].received_quantity is None
    assert document_quantity(session, stamp, inspection.no, sent=True) == expected_stock
    assert source(session, receipt["ledger"]).remaining_quantity == 0
    print("PASS QC receipt, document stock restoration")
    number = inspection.created_ledger_no
    for kind in ("inspection_send", "direct_result_record", "execution_complete", "assignment_create"):
        prior = session.execute(text("""
            SELECT DISTINCT original.ledger_no FROM operation_ledger_line debit
            JOIN material_stock_consumption c ON c.consumer_ledger_line_id=debit.id
            JOIN operation_ledger_line original ON original.id=c.source_ledger_line_id
            JOIN operation_ledger l ON l.no=debit.ledger_no WHERE debit.ledger_no=:number AND l.action_kind=:kind
            AND original.ledger_no <> debit.ledger_no
        """), {"number": number, "kind": kind}).scalar_one()
        blocked(session, stamp, prior)
        undo(session, stamp, number)
        assert not session.scalar(text("""
            SELECT EXISTS(SELECT FROM stock_source_balance b JOIN operation_ledger_line l
                          ON l.id=b.source_ledger_line_id WHERE l.ledger_no=:number AND b.remaining_quantity>0)
        """), {"number": number})
        assert source(session, prior).remaining_quantity == expected_stock
        if kind == "inspection_send":
            with session.begin_nested() as trial:
                check_grouped_inbound(session, stamp, qc, config, task_id, source(session, prior).stock_in_operation_id)
                trial.rollback()
        number = prior
    undo(session, stamp, number)
    assert stamp_input_totals(session, {task_id})[task_id] == 0
    print("PASS inspection, result, completion, assignment and original stamp input")


def check_stamp_output(session, stamp, task_id):
    config = execution_configuration(session, task_id)
    target = execution.stamp_targets(session, stamp, config)[0]
    limit = session.scalar(text("SELECT task_quantity FROM operation_task WHERE id=:id"), {"id": task_id})

    def feed(quantity):
        return operate(session, stamp, "stamp_input", lambda journal: execution.create_stamp_input(
            session, journal, stamp, StampInput(task_id=task_id, quantity=quantity),
        ))

    def output(quantity):
        payload = StampOutput(task_id=task_id, quantity=quantity, qc_task_id=target.qc_task_id)
        return operate(session, stamp, "stamp_output", lambda journal: {
            **execution.create_stamp_output(session, journal, stamp, config, payload), "ledger": journal.no,
        })

    with session.begin_nested() as trial:
        feed(1)
        ticket = output(limit - 1)
        check_ticket(session, stamp, ticket["record_no"], "pending", sender=True)
        assert document_quantity(session, stamp, ticket["record_no"], sent=True) == limit - 1
        expect_rejected(session, lambda: feed(1), "stamp_input_exceeded")
        expect_rejected(session, lambda: output(1), "stamp_input_exceeded")
        cancel(session, stamp, ticket["record_no"])
        undo(session, stamp, output(limit - 1)["ledger"])
        feed(limit - 1)
        trial.rollback()


def check_production(session, task_id, check):
    # Rollback-only, separate fixtures: a process cannot both self-check and send to QC.
    session.execute(text("""
        INSERT INTO process (code, name, department_code, workshop_code)
        VALUES ('TEST-ST-END', '撤回测试末道', 'stamp', 'W-FORGE')
    """))
    route = session.scalar(text("""
        INSERT INTO process_set (scope_kind, scope_code, department_code, product_code, set_version)
        VALUES ('department', 'stamp', 'stamp', 'Z8739', '撤回测试') RETURNING id
    """))
    session.execute(text("""
        INSERT INTO process_set_member (process_set_id, process_code, unit_price, step_no, inspection_after)
        VALUES (:id, 'P-FORGE-01', 0, 1, :check), (:id, 'TEST-ST-END', 0, 2, NULL)
    """), {"id": route, "check": check})
    session.execute(text("UPDATE operation_task SET process_set_id=:id WHERE id=:task"),
                    {"id": route, "task": task_id})
    stamp = actor(session, "stamp", p.HANDOFF_VIEW, p.STAMP_INPUT, p.STAMP_OUTPUT, p.GRIND_ASSIGN, p.GRIND_ISSUE,
                  p.GRIND_RESULT, p.MAIN_INSPECTION, p.MATERIAL_VIEW, p.RETURN_RECEIVE, p.REPAIR_ASSIGN)
    qc = actor(session, "qc", p.HANDOFF_VIEW, p.QC_RECEIVE, p.QC_HISTORY, p.QC_ASSIGN,
               p.QC_INSPECT, p.QC_REINSPECT, p.RETURN_CREATE, p.QC_SCRAP, p.QC_IN, p.TODO_VIEW)
    if stamp_input_totals(session, {task_id})[task_id]:
        check_existing_chain(session, stamp, qc, task_id)
    elif not stamp_output_totals(session, {task_id}):
        check_stamp_output(session, stamp, task_id)

    def stamp_input(qty):
        return operate(session, stamp, "stamp_input", lambda journal: execution.create_stamp_input(
            session, journal, stamp, StampInput(task_id=task_id, quantity=qty),
        ))["record_no"]

    first, second = stamp_input(3), stamp_input(7)
    assert preview_reversal(session, stamp, first)["quantity"] == 3
    original = source(session, first)
    assert original.stock_in_operation_id == source(session, second).stock_in_operation_id
    blocked(session, qc, first)
    key = uuid4()
    result = undo(session, stamp, second, key)
    assert result == undo(session, stamp, second, key)
    blocked(session, stamp, second)
    blocked(session, stamp, result["reversal_ledger_no"])
    assert source(session, first).remaining_quantity == 3
    assert stamp_input_totals(session, {task_id})[task_id] == 3
    config = execution_configuration(session, task_id)
    process = config.members[0]
    worker = piece_worker(session, process)
    payload = CreateAssignmentInput(task_id=task_id, process_code=process, worker_code=worker, quantity=3, materials=[{
        "stock_in_operation_id": original.stock_in_operation_id,
        "quantity": 3,
    }])
    job = operate(session, stamp, "assignment_create", lambda journal: {
        **execution.create_assignment(session, journal, stamp, config, payload), "ledger": journal.no,
    })
    for _ in range(2 if check != 'self' else 0):
        binding = execution.discover_execution(session, assignment_no=job["record_no"])
        target, = config.assignment_targets(process)
        send = InspectionSendInput(qc_task_id=target.qc_task_id, qc_node_code=target.qc_node_code)
        settlement = None
        for _ in range(2):
            binding = execution.discover_execution(session, assignment_no=job["record_no"])
            assert execution.inspection_targets(session, binding, config)
            sent = operate(session, stamp, "inspection_send", lambda journal: {
                **execution.send_inspection(session, journal, stamp, binding, config, send), "ledger": journal.no,
            })
            assert preview_reversal(session, stamp, sent["ledger"])["quantity"] == 3
            current = execution.discover_execution(session, assignment_no=job["record_no"])
            ledger = session.scalar(text("SELECT created_ledger_no FROM processing_record WHERE no=:no"),
                                    {"no": current.processing_record_no})
            assert ledger and (settlement is None or settlement == ledger)
            settlement = ledger
            blocked(session, stamp, job["ledger"])
            blocked(session, stamp, ledger)
            ticket = execution.discover_execution(session, inspection_no=sent["record_no"]).inspection_no
            assert ticket == sent["record_no"]
            check_send(session, stamp, qc, ticket)
            row = check_ticket(session, stamp, ticket, "pending", sender=True)
            assert row.inspection_type == "process" and row.assignment_no == job["record_no"]
            cancel(session, stamp, ticket)
            check_ticket(session, qc, ticket, "cancelled")
        undo(session, stamp, settlement)
    if check != 'self':
        undo(session, stamp, job["ledger"])
        undo(session, stamp, first)
        print("PASS repeated process QC and reversal")
        return
    binding = execution.discover_execution(session, assignment_no=job["record_no"])
    assert binding.processing_record_no is None
    counts = DirectResultInput(passed_quantity=3, repair_quantity=0, lost_quantity=0, scrap_quantity=0)
    result = operate(session, stamp, "direct_result_record", lambda journal: {
        **execution.record_direct_result(session, journal, stamp, binding, config, counts), "ledger": journal.no,
    })
    current = execution.discover_execution(session, assignment_no=job["record_no"])
    assert current.processing_record_no and current.result_no == result["record_no"]
    undo(session, stamp, result["ledger"])
    undo(session, stamp, session.scalar(text("SELECT created_ledger_no FROM processing_record WHERE no=:no"),
                                       {"no": current.processing_record_no}))
    undo(session, stamp, job["ledger"])
    undo(session, stamp, first)
    assert stamp_input_totals(session, {task_id})[task_id] == 0
    print("PASS merged sources, authorization, replay, double reversal and direct results")


def check_shipment(session, task_id):
    warehouse = actor(session, "warehouse", p.WAREHOUSE_SALE_CONFIRM, p.WAREHOUSE_SALE_CANCEL)
    business = actor(session, None, "sales:add", p.SALES_LEDGER)
    task = execution_configuration(session, task_id).task
    order = lock_open_order(session, "order01", purpose="shipment")
    item_id = session.execute(text("SELECT id FROM customer_order_item WHERE order_no='order01'")).scalar_one()
    items = lock_order_items(session, order.order_no, [item_id])
    item = items[item_id]
    qty = item.quantity - item.delivered_quantity
    key = task.product_code, task.finishing_code, task.version
    kinds = {key: read_published_design(session, key).material_kinds}

    first_qty = max(1, qty // 2)

    def opening(journal, quantity):
        identity = accounting.StockIdentity(*key, task.product_code)
        stock_id = accounting.ensure_stock_identities(session, [identity])[identity]
        spec = accounting.ProgressSpec(stock_id, task.route_id)
        progress_id = accounting.reuse_stock_progress(session, [spec])[spec]
        target = accounting.WarehouseKey(stock_id, "WH-04", progress_id, "passed")
        journal.record("test_opening", journal.no)
        journal.post(accounting.PostingBatch(materials=(accounting.MaterialLine(target, quantity),)))
        return {"ledger": journal.no}

    stock = operate(session, warehouse, "test_opening", lambda journal: opening(journal, first_qty))
    extra = operate(session, warehouse, "test_opening", lambda journal: opening(journal, qty))
    credit = source(session, stock["ledger"])
    assert credit.stock_in_warehouse_id == source(session, extra["ledger"]).stock_in_warehouse_id
    payload = ShipmentCreate(order_no=order.order_no, lines=[{
        "order_item_id": item_id, "stock_in_warehouse_id": credit.stock_in_warehouse_id, "quantity": qty,
    }])
    shipment = operate(session, business, "sales_shipment_create", lambda journal: {
        **sales.create_sales_shipment(session, journal, business, payload, order, items, kinds),
        "ledger": journal.no,
    })
    assert preview_reversal(session, business, shipment["ledger"])["quantity"] == qty
    number = shipment["data"]["record_no"]
    action = ShipmentAction(action="confirm")
    locks = lock_delivery_items(session, [item_id])
    confirmed = operate(session, warehouse, "sales_shipment_confirm", lambda journal: {
        **sales.confirm_sales_shipment(session, journal, warehouse, number, action, items, kinds, locks),
        "ledger": journal.no,
    })
    assert session.scalar(text("SELECT status FROM customer_order WHERE no='order01'")) == "completed"
    def milestones():
        return session.execute(text("""
            SELECT confirmed_ledger_no, dispatched_ledger_no, confirmed_by, dispatched_by, confirmed_at, dispatched_at
            FROM sales_shipment WHERE no=:no
        """), {"no": number}).one()

    posted = milestones()
    assert posted.confirmed_ledger_no == posted.dispatched_ledger_no == confirmed["ledger"]
    assert posted.confirmed_by == posted.dispatched_by == warehouse.actor_id
    assert posted.confirmed_at == posted.dispatched_at
    assert confirmed["data"]["state"] == "confirmed"
    assert source(session, stock["ledger"]).remaining_quantity == 0
    assert source(session, extra["ledger"]).remaining_quantity == first_qty
    blocked(session, business, shipment["ledger"])
    undo(session, warehouse, confirmed["ledger"])
    assert all(value is None for value in milestones())
    assert source(session, stock["ledger"]).remaining_quantity == first_qty
    assert source(session, extra["ledger"]).remaining_quantity == qty
    assert session.scalar(text("SELECT status FROM customer_order WHERE no='order01'")) == "published"
    assert lock_order_items(session, order.order_no, [item_id])[item_id].delivered_quantity == item.delivered_quantity
    undo(session, business, shipment["ledger"])
    print("PASS shipment confirmation, stock, order delivery and completion status")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requisition", help="Only check an existing single-line, open warehouse issue document")
    parser.add_argument("--mixed-return", help="Check an unclaimed process inspection result with both categories")
    parser.add_argument("--internal", type=int, nargs=2, metavar=("BALANCE", "TARGET"),
                        help="Check a transfer between adjacent workshop tasks with available stock")
    options = parser.parse_args()
    if os.getenv("APP_ENV") != "development" or not __debug__:
        raise SystemExit("Requires development configuration and enabled assertions")
    registered_schema()
    with SessionLocal() as session:
        try:
            if session.get_bind().url.host != "db" or session.scalar(text("SELECT current_database()")) != "zzmes":
                raise SystemExit("Requires the local Docker development database")
            check_multiple_receipt_lines()
            if options.internal:
                check_internal(session, *options.internal)
            elif options.mixed_return:
                check_mixed_return(session, options.mixed_return)
            elif options.requisition:
                check_pending_requisition(session, options.requisition)
            else:
                task_id = session.execute(text("""
                    SELECT id FROM operation_task WHERE department_code='stamp' AND product_code='Z8739'
                    ORDER BY id LIMIT 1
                """)).scalar_one()
                for check in ('self', 'OP-QC-LINE'):
                    with session.begin_nested() as scenario:
                        check_production(session, task_id, check)
                        scenario.rollback()
                check_shipment(session, task_id)
        finally:
            session.rollback()
            print("Rolled back development test transaction")
