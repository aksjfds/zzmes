from modules.identity.read_api import usernames_by_ids
from modules.planning import api

from database import SessionLocal


def _names(session, rows):
    names = usernames_by_ids(session, {row["actor_id"] for row in rows})
    for row in rows:
        row["actor_name"] = names[row["actor_id"]]


def list_operations(filters, *, actor):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.list_department_operations(session, actor, filters)
        _names(session, result["data"])
        return result


def list_todos(*, actor, cursor=None, limit=50, record_kind=None):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.list_workbench_todos(session, actor, cursor=cursor, limit=limit, record_kind=record_kind)


def read_document(kind, number, *, actor, purpose):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.read_business_document(session, actor, kind, number, print_requested=purpose == "print")
        _names(session, result["data"]["events"])
        return result
