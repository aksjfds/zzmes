"""Coordinate route, parent-state and document locks before material commands."""

from modules.errors import DomainError
from modules.identity.read_api import usernames_by_ids
from modules.sales.rebuilt_customer_api import customer_names_by_codes
from modules.planning import execution_api
from modules.planning import material_api as api
from modules.planning.task_state_api import discover_task_references
from schemas.rebuilt_materials import MaterialOperationEnvelope

from application.material_operation_locks import lock_material_subjects
from application.rebuilt_material_routing import MaterialPolicy
from application.rebuilt_operations import execute_operation
from database import SessionLocal


def _lock(session, task_ids, *, documents=(), cleanup=False):
    references = discover_task_references(session, task_ids)
    lock_material_subjects(session, references, documents=documents, allows_cleanup=cleanup)
    return {row.id: row for row in references}


def create_request(payload, *, request_id, actor):
    def perform(session, journal):
        tasks = discover_task_references(session, [payload.target_task_id])
        lock_material_subjects(session, tasks, write_task_ids={payload.target_task_id})
        return api.create_material_request(session, journal, actor, payload, MaterialPolicy(session))
    return execute_operation(request_id, actor, "material_request_create", payload, MaterialOperationEnvelope, perform)


def create_outbound(payload, *, request_id, actor):
    def perform(session, journal):
        before = api.discover_material(session, request_no=payload.request_no)
        tasks = discover_task_references(session, before.task_ids)
        lock_material_subjects(session, tasks, documents=before.documents, write_task_ids=set(before.task_ids))
        if api.discover_material(session, request_no=payload.request_no) != before:
            raise DomainError("material_request_changed", "申请目标已变化，请重试", status_code=409)
        return api.create_outbound_handoff(session, journal, actor, payload, MaterialPolicy(session))
    return execute_operation(request_id, actor, "material_move_requisition_create", payload, MaterialOperationEnvelope, perform)


def _result_command(payload, request_id, actor, *, internal):
    def perform(session, journal):
        if not internal and payload.repair_balance_id is not None:
            balance = api.repair_scrap_balance(session, actor, payload.repair_balance_id)
            _lock(session, {balance.task_id}, cleanup=True)
            return api.create_repair_scrap_handoff(session, journal, actor, balance, payload)
        selection = api.internal_selection(session, actor, payload) if internal else None
        numbers = (sorted({number for _, number, _ in selection}) if internal
                   else [payload.result_no, *payload.additional_result_nos])

        def discover():
            return execution_api.discover_results(session, numbers)

        before = discover()
        ids = {task_id for binding in before for task_id in binding.task_ids}
        documents = tuple(doc for binding in before for doc in binding.documents)
        if internal:
            ids.add(payload.target_task_id)
        _lock(session, ids, documents=documents, cleanup=not internal)
        if discover() != before:
            raise DomainError("material_result_changed", "本次检验关联已变化，请重试", status_code=409)
        policy = MaterialPolicy(session)
        if internal:
            if api.internal_selection(session, actor, payload) != selection:
                raise DomainError("transfer_changed", "可移料数量已变化，请刷新", status_code=409)
            return api.create_internal_handoff(session, journal, actor, before, payload, policy.transfer, selection)
        return api.create_inbound_handoff(session, journal, actor, before[0], payload, policy.inbound,
                                          additional_bindings=before[1:])
    return execute_operation(request_id, actor, "material_move_internal_create" if internal else "material_move_inbound_create",
                             payload, MaterialOperationEnvelope, perform)


def create_inbound(payload, *, request_id, actor):
    return _result_command(payload, request_id, actor, internal=False)


def create_internal(payload, *, request_id, actor):
    return _result_command(payload, request_id, actor, internal=True)


def act_document(document_no, payload, *, request_id, actor):
    def perform(session, journal):
        if payload.action == "cancel":
            return api.cancel_document(session, journal, actor, document_no, payload.reason or "取消单据")
        before = api.discover_material(session, move_no=document_no)
        _lock(session, before.task_ids, documents=before.documents, cleanup=True)
        if api.discover_material(session, move_no=document_no) != before:
            raise DomainError("document_changed", "单据已变化，请重试", status_code=409)
        return api.receive_handoff(session, journal, actor, document_no, payload)
    action = {"cancel": "document_cancel", "confirm": "material_move_receive"}[payload.action]
    return execute_operation(request_id, actor, action, payload, MaterialOperationEnvelope, perform, document_no=document_no)


def _read(perform, *, history=False):
    with SessionLocal(info={"ledger_history": history}) as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return perform(session)


def quality_materials(actor, **filters):
    return _read(lambda session: api.list_quality_materials(session, actor, **filters))


def list_bins(actor):
    return _read(lambda session: api.list_bins(session, actor))


def list_stock(actor, **filters):
    return _read(lambda session: api.list_warehouse_stock(session, actor, **filters))


def request_stock(task_id, *, actor, **filters):
    def read(session):
        task, = discover_task_references(session, [task_id])
        return api.list_warehouse_stock(session, actor, task=task, policy=MaterialPolicy(session), **filters)
    return _read(read)


def request_tasks(actor, **filters):
    return _read(lambda session: api.list_request_tasks(session, actor, **filters))


def list_requests(actor, **filters):
    return _read(lambda session: api.list_requests(session, actor, **filters))


def _document_actors(session, result):
    rows = result["data"] if isinstance(result["data"], list) else [result["data"]]
    sales = [row for row in rows if row["document_type"] == "sales_shipment"]
    if sales:
        customers = customer_names_by_codes(session, {row["customer_code"] for row in sales})
        for row in sales:
            row["customer_name"] = customers[row["customer_code"]]
        rows = [row for row in rows if row["document_type"] != "sales_shipment"]
    ids = {row[key] for row in rows for key in ("issuer_id", "receiver_id") if row[key] is not None}
    names = usernames_by_ids(session, ids)
    for row in rows:
        row["issuer_name"] = names.get(row.pop("issuer_id"))
        row["receiver_name"] = names.get(row.pop("receiver_id"))
    return result


def list_material_documents(actor, **filters):
    return _read(lambda session: _document_actors(session, api.list_material_documents(session, actor, **filters)),
                 history=True)


def get_material_document(number, *, actor, scan=False):
    return _read(lambda session: _document_actors(session, api.read_material_document(session, actor, number, scan=scan)),
                 history=True)


def result_destinations(number, kind, *, actor, repair_balance_id=None):
    def read(session):
        if (number is None) == (repair_balance_id is None) or (repair_balance_id is not None and kind != "scrap"):
            raise DomainError("inbound_source_invalid", "请选择要入库的物料")
        bins = api.list_bins(session, actor)["data"]
        policy = MaterialPolicy(session, bin_codes=[row["code"] for row in bins])
        if repair_balance_id is not None:
            return api.repair_scrap_destinations(session, actor, repair_balance_id, policy.destinations)
        binding = execution_api.discover_execution(session, result_no=number)
        return api.result_destination_options(session, actor, binding, kind, policy.destinations)
    return _read(read)


def stock_editions(actor, keyword):
    return _read(lambda session: api.stock_editions(session, actor, keyword))


def stock_entry_options(actor, payload):
    return _read(lambda session: api.stock_entry_options(session, actor, payload, MaterialPolicy(session).catalog))


def transfer_stock(payload, *, request_id, actor):
    def perform(session, journal):
        keys = api.stock_edition_keys(session, [payload.stock_in_warehouse_id])
        lock_material_subjects(session, (), products={key[0] for key in keys})
        return api.transfer_stock(session, journal, actor, payload)

    return execute_operation(request_id, actor, "warehouse_transfer", payload, MaterialOperationEnvelope, perform)


def register_stock(payload, *, request_id, actor):
    def perform(session, journal):
        lock_material_subjects(session, (), products=(payload.product_code,))
        return api.register_stock(session, journal, actor, payload, MaterialPolicy(session).catalog)

    return execute_operation(request_id, actor, "manual_stock", payload, MaterialOperationEnvelope, perform)


def purchase_options(actor, after_id, limit, keyword=""):
    return _read(lambda session: api.purchase_options(session, actor, after_id, limit, keyword))


def receive_purchase(payload, *, request_id, actor):
    def perform(session, journal):
        tasks = discover_task_references(session, [payload.task_id])
        lock_material_subjects(session, tasks, write_task_ids={payload.task_id})
        return api.receive_purchase(session, journal, actor, payload)
    return execute_operation(request_id, actor, "purchase_receipt", payload, MaterialOperationEnvelope, perform)
