"""Lock a sent document before cancellation and read its total quantity."""

from sqlalchemy import func, select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import Inspection
from modules.planning.persistence_rebuilt_inventory import MaterialMove, MaterialMoveLine
from modules.planning.rebuilt_handoff_queries import visible_document


def _visible_head(session, actor, number):
    head = visible_document(session, actor, number)
    if head is None:
        raise DomainError("document_not_pending", "单据不存在或不可见", status_code=409)
    return head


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
