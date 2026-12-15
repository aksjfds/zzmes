"""Coordinate route, parent-state and document locks before material commands."""

from modules.errors import DomainError
from modules.planning import execution_api
from modules.planning import material_api as api
from modules.planning.task_state_api import discover_task_references
from schemas.rebuilt_materials import MaterialOperationEnvelope

from application.material_operation_locks import lock_material_subjects
from application.rebuilt_material_routing import MaterialPolicy
from application.rebuilt_operations import execute_operation
from database import SessionLocal


def _lock(session, task_ids, *, documents=(), cleanup=False, completed=False):
    references = discover_task_references(session, task_ids)
    lock_material_subjects(session, references, documents=documents, allows_cleanup=cleanup, allows_completed=completed)
    return {row.id: row for row in references}


def create_request(payload, *, request_id, actor):
    def perform(session, journal):
        _lock(session, [payload.target_task_id])
        return api.create_material_request(session, journal, actor, payload, MaterialPolicy(session).request)
    return execute_operation(request_id, actor, "material_request_create", payload, MaterialOperationEnvelope, perform)


def create_outbound(payload, *, request_id, actor):
    def perform(session, journal):
        before = api.discover_material(session, request_no=payload.request_no)
        _lock(session, before.task_ids, documents=before.documents)
        if api.discover_material(session, request_no=payload.request_no) != before:
            raise DomainError("material_request_changed", "申请目标已变化，请重试", status_code=409)
        return api.create_outbound_handoff(session, journal, actor, payload, MaterialPolicy(session).request)
    return execute_operation(request_id, actor, "material_handoff_requisition_create", payload, MaterialOperationEnvelope, perform)


def _result_command(payload, request_id, actor, *, internal):
    def perform(session, journal):
        before = execution_api.discover_execution(session, result_no=payload.result_no)
        ids = set(before.task_ids)
        if internal:
            ids.add(payload.target_task_id)
        _lock(session, ids, documents=before.documents, cleanup=not internal)
        if execution_api.discover_execution(session, result_no=payload.result_no) != before:
            raise DomainError("material_result_changed", "本次检验关联已变化，请重试", status_code=409)
        policy = MaterialPolicy(session)
        if internal:
            return api.create_internal_handoff(session, journal, actor, before, payload, policy.transfer)
        return api.create_inbound_handoff(session, journal, actor, before, payload, policy.inbound)
    return execute_operation(request_id, actor, "material_handoff_internal_create" if internal else "material_handoff_inbound_create",
                             payload, MaterialOperationEnvelope, perform)


def create_inbound(payload, *, request_id, actor):
    return _result_command(payload, request_id, actor, internal=False)


def create_internal(payload, *, request_id, actor):
    return _result_command(payload, request_id, actor, internal=True)


def act_handoff(handoff_no, payload, *, request_id, actor):
    def perform(session, journal):
        before = api.discover_material(session, handoff_no=handoff_no)
        cleanup = payload.action == "receive" or before.handoff_type in {"warehouse_in", "scrap_in"}
        completed = payload.action == "issue" and before.handoff_type in {"requisition", "operation_transfer"}
        _lock(session, before.task_ids, documents=before.documents, cleanup=cleanup, completed=completed)
        if api.discover_material(session, handoff_no=handoff_no) != before:
            raise DomainError("material_handoff_changed", "交接关联已变化，请重试", status_code=409)
        command = api.issue_handoff if payload.action == "issue" else api.receive_handoff
        return command(session, journal, actor, handoff_no)
    return execute_operation(request_id, actor, f"material_handoff_{payload.action}", payload,
                             MaterialOperationEnvelope, perform, handoff_no=handoff_no)


def _read(perform):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return perform(session)


def list_bins(actor):
    return _read(lambda session: api.list_bins(session, actor))


def list_stock(actor, **filters):
    return _read(lambda session: api.list_warehouse_stock(session, actor, **filters))


def request_stock(task_id, *, actor, **filters):
    def read(session):
        task, = discover_task_references(session, [task_id])
        return api.list_warehouse_stock(session, actor, task=task, eligible=MaterialPolicy(session).eligible, **filters)
    return _read(read)


def source_options(balance_id, *, actor, task_id=None, **filters):
    def read(session):
        task = discover_task_references(session, [task_id])[0] if task_id is not None else None
        return api.warehouse_source_options(session, actor, balance_id, task=task,
                                             eligible=MaterialPolicy(session).request if task else None, **filters)
    return _read(read)


def list_requests(actor, **filters):
    return _read(lambda session: api.list_requests(session, actor, **filters))


def get_request(number, *, actor):
    return _read(lambda session: api.read_request(session, actor, number))


def list_handoffs(actor, **filters):
    return _read(lambda session: api.list_handoffs(session, actor, **filters))


def get_handoff(number, *, actor):
    return _read(lambda session: api.read_handoff(session, actor, number))


def result_destinations(number, kind, *, actor):
    def read(session):
        binding = execution_api.discover_execution(session, result_no=number)
        bins = api.list_bins(session, actor)["data"]
        policy = MaterialPolicy(session, bin_codes=[row["code"] for row in bins])
        return api.result_destination_options(session, actor, binding, kind, policy.destinations)
    return _read(read)
