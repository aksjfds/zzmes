from modules.identity.read_api import matching_operator_ids, operator_names, usernames_by_ids
from modules.planning import api
from modules.sales.rebuilt_customer_api import customer_names_by_codes

from database import SessionLocal


def _names(session, rows):
    names = usernames_by_ids(session, {row["actor_id"] for row in rows})
    for row in rows:
        row["actor_name"] = names[row["actor_id"]]


def list_operations(filters, *, actor):
    with SessionLocal(info={"ledger_history": True}) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        ids = matching_operator_ids(filters.actor_name) if filters.actor_name else None
        result = api.list_department_operations(session, actor, filters, operator_ids=ids)
        rows = result["data"]
        names = operator_names(session, {row["actor_id"] for row in rows})
    # Reversal checks must see active facts, not the historical rows used above.
    with SessionLocal() as active:
        active.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        allowed = api.reversible_operations(active, actor, rows)
    for row in rows:
        row.update(actor_name=names[row["actor_id"]], can_reverse=row["no"] in allowed)
    return result


def list_todos(*, actor, page_number=None, cursor=None, limit=50, record_kind=None):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return api.list_workbench_todos(session, actor, cursor=cursor, page_number=page_number, limit=limit, record_kind=record_kind)


def read_document(kind, number, *, actor, purpose):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        result = api.read_business_document(session, actor, kind, number, print_requested=purpose == "print")
        header = result["data"]["header"]
        if "customer_code" in header:
            code = header["customer_code"]
            header["customer_name"] = customer_names_by_codes(session, {code})[code]
        _names(session, result["data"]["events"])
        return result
