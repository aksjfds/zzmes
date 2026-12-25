from dataclasses import asdict

from domain import permissions as p
from modules.errors import DomainError
from modules.planning import execution_api as api
from modules.planning.task_state_api import discover_task_references
from schemas.rebuilt_workshop import WorkshopMutationEnvelope

from application.material_operation_locks import lock_material_subjects
from application.rebuilt_operations import execute_operation
from application.rebuilt_workshop_routing import execution_configuration, execution_configurations
from database import SessionLocal


def _lock_configuration(session, task_id, *, binding=None, cleanup=False, dispatch=False):
    before = execution_configuration(session, task_id)
    ids = {task_id, *(target.qc_task_id for target in before.inspection_targets)}
    if binding is not None:
        ids.update(binding.task_ids)
    references = discover_task_references(session, ids)
    lock_material_subjects(
        session, references, documents=binding.documents if binding else (), allows_cleanup=cleanup,
        write_task_ids={task_id} if dispatch else frozenset(),
    )
    config = execution_configuration(session, task_id)
    if config != before:
        raise DomainError("execution_configuration_changed", "执行配置已变化，请重新提交", status_code=409)
    return config


def create_stamp_input(payload, *, request_id, actor):
    def perform(session, journal):
        references = discover_task_references(session, {payload.task_id})
        lock_material_subjects(session, references, write_task_ids={payload.task_id})
        return {"data": api.create_stamp_input(session, journal, actor, payload)}

    return execute_operation(request_id, actor, "stamp_input", payload, WorkshopMutationEnvelope, perform)


def create_assignment(payload, *, request_id, actor):
    def perform(session, journal):
        config = _lock_configuration(session, payload.task_id, dispatch=True)
        return {"data": api.create_assignment(session, journal, actor, config, payload)}
    return execute_operation(request_id, actor, "assignment_create", payload, WorkshopMutationEnvelope, perform)


def _command(kind, number, payload, request_id, actor, action, command):
    def perform(session, journal):
        binding = api.discover_execution(session, **{kind: number})
        config = _lock_configuration(session, binding.task_id, binding=binding, cleanup=True)
        if api.discover_execution(session, **{kind: number}) != binding:
            raise DomainError("execution_document_changed", "作业关联已变化，请重试整笔操作", status_code=409)
        return {"data": command(session, journal, actor, binding, config, payload)}
    return execute_operation(request_id, actor, action, payload, WorkshopMutationEnvelope, perform, **{kind: number})


def create_repair(result_no, payload, *, request_id, actor):
    return _command("result_no", result_no, payload, request_id, actor, "repair_create", api.create_repair)


def send_freeze_transfer(payload, *, request_id, actor):
    def perform(session, journal):
        references = discover_task_references(session, {payload.task_id})
        lock_material_subjects(session, references, allows_cleanup=True, write_task_ids={payload.task_id})
        return {"data": api.send_freeze_transfer(session, journal, actor, payload)}

    return execute_operation(request_id, actor, "freeze_transfer", payload, WorkshopMutationEnvelope, perform)


def send_main_inspection(payload, *, request_id, actor):
    def perform(session, journal):
        config = _lock_configuration(session, payload.task_id, dispatch=True)
        return {"data": api.send_main_inspection(session, journal, actor, config, payload)}
    return execute_operation(request_id, actor, "inspection_send", payload, WorkshopMutationEnvelope, perform)


def send_inspection(kind, number, payload, *, request_id, actor):
    return _command(kind, number, payload, request_id, actor, "inspection_send", api.send_inspection)


def record_direct_result(kind, number, payload, *, request_id, actor):
    return _command(kind, number, payload, request_id, actor, "direct_result_record", api.record_direct_result)


def receive_inspection(inspection_no, payload, *, request_id, actor):
    def command(session, journal, actor, binding, config, payload):
        return api.receive_inspection(session, journal, actor, binding.inspection_no, payload)
    return _command("inspection_no", inspection_no, payload, request_id, actor, "inspection_receive", command)


def assign_inspection(inspection_no, payload, *, request_id, actor):
    def command(session, journal, actor, binding, config, payload):
        return api.assign_inspection(session, journal, actor, binding, payload)
    return _command("inspection_no", inspection_no, payload, request_id, actor, "quality_assignment_create", command)


def record_result(quality_assignment_no, payload, *, request_id, actor):
    return _command("quality_assignment_no", quality_assignment_no, payload, request_id, actor,
                    "inspection_result_record", api.record_quality_result)


def open_transfer(result_no, payload, *, request_id, actor):
    def command(session, journal, actor, binding, config, payload):
        return api.create_result_transfer(session, journal, actor, binding)
    return _command("result_no", result_no, payload, request_id, actor, "qc_direct_transfer_create", command)


def receive_transfer(move_no, payload, *, request_id, actor):
    def command(session, journal, actor, binding, config, payload):
        return api.receive_result_transfer(session, journal, actor, binding, payload)
    return _command("move_no", move_no, payload, request_id, actor, "qc_direct_transfer_receive", command)


def _read(perform):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        return perform(session)


def inspection_destinations(kind, number, *, actor):
    def read(session):
        binding = api.discover_execution(session, **{kind: number})
        api.require_execution_reader(session, actor, binding, for_submission=True)
        config = execution_configuration(session, binding.task_id)
        targets = api.inspection_targets(session, binding, config)
        if targets and not binding.repair_no:
            p.require_grant(actor.permissions, p.MAIN_INSPECTION if targets[0].inspection_type == "main" else p.GRIND_ISSUE)
        return {"data": [asdict(target) for target in targets]}
    return _read(read)


def dispatch_executions(actor, **filters):
    return _read(lambda session: api.list_dispatch_executions(
        session, actor, configuration=execution_configurations, **filters,
    ))


def dispatch_materials(actor, **filters):
    def read(session):
        page = api.list_dispatch_materials(session, actor, **filters)
        ids = {row["task_id"] for row in page["data"] if row["ready_for_main"]}
        destinations = {
            task_id: [asdict(target) for target in config.inspection_targets if target.inspection_type == "main"]
            for task_id, config in execution_configurations(session, ids).items()
        }
        for row in page["data"]:
            row["main_targets"] = destinations[row["task_id"]] if row.pop("ready_for_main") else []
        return page
    return _read(read)


def assignment_stock_options(task_id, process_code, *, actor, after_id, limit, balance_id=None):
    return _read(lambda session: api.dispatch_source_options(
        session, actor, execution_configuration(session, task_id), process_code, after_id=after_id, limit=limit,
        balance_id=balance_id,
    ))


def repair_source_options(result_no, *, actor):
    return _read(lambda session: api.repair_source_options(session, actor, result_no))


def result_detail(result_no, *, actor):
    return _read(lambda session: api.read_result(session, actor, result_no))


def inspection_list(*, actor, page_number=None, state, before_no=None, limit=50):
    return _read(lambda session: api.list_inspections(session, actor, state=state, before_no=before_no, page_number=page_number, limit=limit))


def inspection_assignments(inspection_no, *, actor, before_no=None, limit=50):
    return _read(lambda session: api.list_quality_assignments(
        session, actor, inspection_no, before_no=before_no, limit=limit,
    ))


def stamp_targets(task_id, actor):
    def read(session):
        config = execution_configuration(session, task_id)
        return {"data": [asdict(target) for target in api.stamp_targets(session, actor, config)]}
    return _read(read)


def create_stamp_output(payload, *, request_id, actor):
    def perform(session, journal):
        config = _lock_configuration(session, payload.task_id, dispatch=True)
        return {"data": api.create_stamp_output(session, journal, actor, config, payload)}
    return execute_operation(request_id, actor, "stamp_output", payload, WorkshopMutationEnvelope, perform)


def reinspect_stamp(result_no, payload, *, request_id, actor):
    return _command("result_no", result_no, payload, request_id, actor, "stamp_reinspect", api.reinspect_stamp)
