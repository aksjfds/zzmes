"""Send the reserved business document without moving or reserving stock again."""

from sqlalchemy import func, select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import Inspection
from modules.planning.persistence_rebuilt_inventory import MaterialMove, MaterialMoveLine
from modules.planning.rebuilt_handoff_queries import document_actions, visible_document
from modules.planning.rebuilt_material_facts import discover_material


def _visible_head(session, actor, number):
    head = visible_document(session, actor, number)
    if head is None:
        raise DomainError("document_not_pending", "单据不存在或不可见", status_code=409)
    return head


def send_task_ids(session, actor, number):
    head = _visible_head(session, actor, number)
    if head.move_type in {"requisition", "operation_transfer"}:
        return discover_material(session, move_no=number).task_ids
    return ()


def lock_pending_document(session, actor, number):
    head = _visible_head(session, actor, number)
    model = Inspection if head.move_type == "inspection" else MaterialMove
    document = session.get(model, number, with_for_update=True, populate_existing=True)
    if not document or document.received_at or document.reversed_by or document.sent_at != head.sent_at:
        raise DomainError("document_not_pending", "单据已办理，请刷新后重试", status_code=409)
    return head, document


def document_quantity(session, document):
    if isinstance(document, Inspection):
        return document.quantity
    return int(session.scalar(select(func.sum(MaterialMoveLine.quantity)).where(
        MaterialMoveLine.move_no == document.no,
    )))


def send_document(session, journal, actor, number):
    head, document = lock_pending_document(session, actor, number)
    if document.sent_at is not None:
        raise DomainError("document_already_sent", "单据已发出，请勿重复操作", status_code=409)
    can_send, _, _ = document_actions(actor, head, receiver_scope=False)
    if not can_send:
        raise DomainError("document_send_denied", "仅开单人或发方主管可发出", status_code=403)
    quantity = document_quantity(session, document)
    kind = "inspection" if isinstance(document, Inspection) else "material_move"
    journal.record(kind, number)
    document.sent_by = actor.actor_id
    document.sent_at = journal.operated_at
    document.sent_ledger_no = journal.no
    return {"data": {"record_kind": kind, "record_no": number, "quantity": quantity, "state": "pending"}}
