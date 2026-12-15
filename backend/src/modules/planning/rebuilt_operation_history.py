"""Paged immutable evidence and one-hop material edges, without reversal behavior."""

from sqlalchemy import func, or_, select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_ledger import (
    MaterialStockConsumption,
    OperationLedger,
    OperationLedgerLine,
)
from modules.planning.rebuilt_ledger_feed import ledger_query, read_record_operations
from modules.planning.rebuilt_read_paging import read_page


def require_visible_operation(session, actor, number):
    row = session.execute(ledger_query(session, actor).where(OperationLedger.no == number)).mappings().one_or_none()
    if row is None:
        raise DomainError("operation_not_found", "流水不存在或无权查看", status_code=404)
    return dict(row)


def read_operation_detail(session, actor, number, *, after_line_no=0, limit=100):
    header = require_visible_operation(session, actor, number)
    rows = [dict(row) for row in session.execute(select(
        *OperationLedgerLine.__table__.c,
    ).where(OperationLedgerLine.ledger_no == number, OperationLedgerLine.line_no > after_line_no).order_by(
        OperationLedgerLine.line_no,
    ).limit(limit + 1)).mappings()]
    page = rows[:limit]
    ids = {row["id"] for row in page}
    counts = {}
    for field, label in ((MaterialStockConsumption.consumer_ledger_line_id, "source_edge_count"),
                         (MaterialStockConsumption.output_ledger_line_id, "produced_from_edge_count")):
        counts[label] = dict(session.execute(select(field, func.count()).where(field.in_(ids)).group_by(field)).all())
    for row in page:
        row.update({key: values.get(row["id"], 0) for key, values in counts.items()})
    return {"data": {**header, "lines": page, "next_line_no": page[-1]["line_no"] if len(rows) > limit else None}}


def read_material_trace(session, actor, line_id, *, direction, after_edge_id=0, limit=100):
    if direction not in {"sources", "consumers"}:
        raise DomainError("material_trace_direction_invalid", "追溯方向无效", status_code=422)
    line = session.get(OperationLedgerLine, line_id)
    if line is None or line.quantity_delta == 0:
        raise DomainError("material_trace_line_invalid", "请选择真实实物流水行", status_code=404)
    require_visible_operation(session, actor, line.ledger_no)
    edge = MaterialStockConsumption
    condition = (or_(edge.consumer_ledger_line_id == line_id, edge.output_ledger_line_id == line_id)
                 if direction == "sources" else edge.source_ledger_line_id == line_id)
    rows, following = read_page(session, select(*edge.__table__.c).where(condition, edge.id > after_edge_id),
                                 ("id",), limit=limit)
    # This endpoint uses a numeric edge cursor; no unbounded recursive expansion is performed.
    return {"data": rows, "next_after_edge_id": rows[-1]["id"] if following else None}


def read_operation_trace(session, actor, kind, number, *, cursor=None, limit=50):
    return read_record_operations(session, actor, kind, number, cursor=cursor, limit=limit)
