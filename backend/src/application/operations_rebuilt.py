from modules.identity.read_api import operator_names
from modules.planning import api
from schemas.rebuilt_operations import ReversalResult

from application.rebuilt_operations import execute_operation
from database import SessionLocal


def _names(session, rows):
    names = operator_names(session, {row["actor_id"] for row in rows})
    for row in rows:
        row["actor_name"] = names[row["actor_id"]]


def preview_reversal(number, *, actor):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.preview_reversal(session, actor, number)


def reverse_operation(number, payload, *, actor, request_id):
    def perform(session, journal):
        return api.reverse_operation(session, journal, actor, number, payload.reason)

    return execute_operation(request_id, actor, "operation_reverse", payload, ReversalResult, perform, ledger_no=number)


def read_operation(number, *, actor, after_line_no=0, limit=100):
    with SessionLocal(info={"ledger_history": True}) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.read_operation_detail(session, actor, number, after_line_no=after_line_no, limit=limit)
        _names(session, [result["data"]])
        return result


def operation_trace(kind, number, *, actor, cursor=None, limit=50):
    with SessionLocal(info={"ledger_history": True}) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.read_operation_trace(session, actor, kind, number, cursor=cursor, limit=limit)
        _names(session, result["data"])
        return result


def material_trace(line_id, *, actor, direction, after_edge_id=0, limit=100):
    with SessionLocal(info={"ledger_history": True}) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.read_material_trace(session, actor, line_id, direction=direction, after_edge_id=after_edge_id, limit=limit)
