from modules.identity.read_api import usernames_by_ids
from modules.planning import api

from database import SessionLocal


def _names(session, rows):
    names = usernames_by_ids(session, {row["actor_id"] for row in rows})
    for row in rows:
        row["actor_name"] = names[row["actor_id"]]


def read_operation(number, *, actor, after_line_no=0, limit=100):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.read_operation_detail(session, actor, number, after_line_no=after_line_no, limit=limit)
        _names(session, [result["data"]])
        return result


def operation_trace(kind, number, *, actor, cursor=None, limit=50):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.read_operation_trace(session, actor, kind, number, cursor=cursor, limit=limit)
        _names(session, result["data"])
        return result


def material_trace(line_id, *, actor, direction, after_edge_id=0, limit=100):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.read_material_trace(session, actor, line_id, direction=direction, after_edge_id=after_edge_id, limit=limit)
