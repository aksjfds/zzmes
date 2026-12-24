"""Actual execution roots and their live, explicitly attributable material sources."""

from dataclasses import dataclass

from domain import permissions as p
from domain.material_posting import SourceRef
from sqlalchemy import func, select

from modules.errors import DomainError
from modules.planning.persistence_rebuilt_execution import (
    Assignment,
    Inspection,
    InspectionResult,
    OperationTask,
    ProcessingRecord,
    QualityAssignment,
    Repair,
)
from modules.planning.persistence_rebuilt_inventory import (
    MaterialMove,
    MaterialMoveLine,
    Stock,
    StockInOperation,
    StockSourceBalance,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedger, OperationLedgerLine
from modules.planning.rebuilt_operation_locks import DocumentKey
from modules.planning.rebuilt_stock_keys import BalanceRef, OperationKey


@dataclass(frozen=True, slots=True)
class ExecutionBinding:
    task_id: int
    assignment_no: str | None
    repair_no: str | None
    processing_record_no: str | None
    inspection_no: str | None
    quality_assignment_no: str | None
    result_no: str | None
    move_no: str | None
    task_ids: tuple[int, ...]
    documents: tuple[DocumentKey, ...]


@dataclass(frozen=True, slots=True)
class HeldSource:
    source_ledger_line_id: int
    quantity: int
    balance: object

    @property
    def ref(self):
        return BalanceRef("operation", self.balance.id)

    @property
    def source(self):
        return SourceRef(ledger_line_id=self.source_ledger_line_id)


def found(session, model, number):
    row = session.get(model, number, populate_existing=True)
    if row is None:
        raise DomainError("execution_record_missing", "作业单据不存在", status_code=404)
    return row


def discover_execution(session, **reference):
    if len(reference) != 1:
        raise ValueError("Discover one execution root")
    kind, number = next(iter(reference.items()))
    models = {"assignment_no": Assignment, "repair_no": Repair, "processing_record_no": ProcessingRecord,
              "inspection_no": Inspection, "quality_assignment_no": QualityAssignment,
              "result_no": InspectionResult, "move_no": MaterialMove}
    row = found(session, models[kind], number)
    assignment = repair = record = inspection = quality = result = handoff = None
    if kind == "move_no":
        handoff = row
        if row.move_type != "return_transfer":
            raise DomainError("execution_handoff_invalid", "此入口只处理QC与生产之间的直接交接")
        result_ids = set(session.scalars(select(MaterialMoveLine.inspection_result_no).where(
            MaterialMoveLine.move_no == number,
        )))
        if len(result_ids) != 1 or None in result_ids:
            raise DomainError("execution_handoff_invalid", "交接未关联同一次检验结果")
        result = found(session, InspectionResult, result_ids.pop())
    elif kind == "result_no":
        result = row
    elif kind == "quality_assignment_no":
        quality = row
    elif kind == "inspection_no":
        inspection = row
    elif kind == "processing_record_no":
        record = row
    elif kind == "repair_no":
        repair = row
    else:
        assignment = row
    if result is not None:
        if result.inspection_no:
            inspection = found(session, Inspection, result.inspection_no)
        else:
            record = found(session, ProcessingRecord, result.processing_record_no)
    if quality is not None:
        inspection = found(session, Inspection, quality.inspection_no)
    if inspection is not None and inspection.processing_record_no:
        record = found(session, ProcessingRecord, inspection.processing_record_no)
    if record is not None:
        assignment = found(session, Assignment, record.assignment_no) if record.assignment_no else None
        repair = found(session, Repair, record.repair_no) if record.repair_no else None
    if repair is not None and assignment is None and repair.assignment_no:
        assignment = found(session, Assignment, repair.assignment_no)
    if record is None and (repair or assignment):
        match = ProcessingRecord.repair_no == repair.no if repair else (
            (ProcessingRecord.assignment_no == assignment.no) & ProcessingRecord.repair_no.is_(None)
        )
        record = session.scalar(select(ProcessingRecord).where(match))
    if record is not None:
        inspection = inspection or session.scalar(select(Inspection).where(Inspection.processing_record_no == record.no))
        result = result or session.scalar(select(InspectionResult).where(InspectionResult.processing_record_no == record.no))
    if inspection is not None:
        quality = quality or session.scalar(select(QualityAssignment).where(QualityAssignment.inspection_no == inspection.no))
        result = result or session.scalar(select(InspectionResult).where(InspectionResult.inspection_no == inspection.no))
    return _binding(assignment, repair, record, inspection, quality, result, handoff)


def _binding(assignment, repair, record, inspection, quality, result, handoff):
    task_id = (inspection or repair or assignment).task_id
    task_ids = {task_id}
    if inspection is not None:
        task_ids.add(inspection.qc_task_id)
    values = [("assignment", assignment), ("repair", repair), ("processing_record", record),
              ("inspection", inspection), ("quality_assignment", quality), ("inspection_result", result),
              ("material_move", handoff)]
    return ExecutionBinding(
        task_id, assignment.no if assignment else None, repair.no if repair else None, record.no if record else None,
        inspection.no if inspection else None, quality.no if quality else None,
        result.no if result else None, handoff.no if handoff else None, tuple(sorted(task_ids)),
        tuple(DocumentKey(name, item.no) for name, item in values if item is not None),
    )


@dataclass(frozen=True, slots=True)
class ResultExecution:
    binding: ExecutionBinding
    task: OperationTask
    result: InspectionResult
    inspection: Inspection | None
    assignment: Assignment | None
    repair: Repair | None
    record: ProcessingRecord | None
    quality: QualityAssignment | None


def result_executions(session, numbers):
    """Resolve current result chains together. Never reuse a pre-lock ORM snapshot."""
    numbers = tuple(numbers)
    if not numbers:
        return ()
    query = select(
        InspectionResult, Inspection, QualityAssignment, ProcessingRecord, Repair, Assignment, OperationTask,
    ).select_from(InspectionResult).outerjoin(
        Inspection, Inspection.no == InspectionResult.inspection_no,
    ).outerjoin(
        QualityAssignment, QualityAssignment.inspection_no == Inspection.no,
    ).outerjoin(
        ProcessingRecord, ProcessingRecord.no == func.coalesce(Inspection.processing_record_no,
                                                              InspectionResult.processing_record_no),
    ).outerjoin(Repair, Repair.no == ProcessingRecord.repair_no).outerjoin(
        Assignment, Assignment.no == func.coalesce(ProcessingRecord.assignment_no, Repair.assignment_no),
    ).join(OperationTask, OperationTask.id == InspectionResult.task_id).where(
        InspectionResult.no.in_(set(numbers)),
    ).execution_options(populate_existing=True)
    rows = {}
    for result, inspection, quality, record, repair, assignment, task in session.execute(query):
        if (result.no in rows or result.inspection_no and not inspection
                or result.processing_record_no and not record
                or inspection and inspection.processing_record_no and not record
                or record and record.repair_no and not repair
                or record and record.assignment_no and not assignment
                or repair and repair.assignment_no and not assignment
                or not (inspection or assignment or repair)):
            raise DomainError("execution_record_missing", "作业单据不存在", status_code=404)
        binding = _binding(assignment, repair, record, inspection, quality, result, None)
        if binding.task_id != task.id:
            raise DomainError("material_result_changed", "本次检验关联已变化，请重试", status_code=409)
        rows[result.no] = ResultExecution(binding, task, result, inspection, assignment, repair, record, quality)
    if rows.keys() != set(numbers):
        raise DomainError("execution_record_missing", "作业单据不存在", status_code=404)
    return tuple(rows[number] for number in numbers)


def discover_results(session, numbers):
    return tuple(row.binding for row in result_executions(session, numbers))


def execution_rows(session, binding):
    assignment = found(session, Assignment, binding.assignment_no) if binding.assignment_no else None
    repair = found(session, Repair, binding.repair_no) if binding.repair_no else None
    task = found(session, OperationTask, binding.task_id)
    return assignment, repair, task


def execution_quantity(assignment, repair):
    return repair.quantity if repair is not None else assignment.quantity


def fact_values(journal, actor):
    return {"created_by": actor.actor_id, "created_at": journal.operated_at, "created_ledger_no": journal.no}


def sent_fact_values(journal, actor):
    # 创建与发出共享开单流水和时间，单据只转入一次在单物料。
    return {**fact_values(journal, actor), "sent_by": actor.actor_id,
            "sent_at": journal.operated_at, "sent_ledger_no": journal.no}


def operation_key(row, **changes):
    fields = {name: getattr(row, name) for name in OperationKey.__dataclass_fields__}
    fields.update(changes)
    return OperationKey(**fields)


def live_sources(session, ledger_no, *, task_id=None, stock_id=None, worker_code=None, inspector_code=None,
                 quality_status=None):
    statement = select(StockSourceBalance, StockInOperation).select_from(StockSourceBalance).join(
        OperationLedgerLine, OperationLedgerLine.id == StockSourceBalance.source_ledger_line_id,
    ).join(StockInOperation, StockInOperation.id == StockSourceBalance.stock_in_operation_id).where(
        OperationLedgerLine.ledger_no == ledger_no, StockSourceBalance.remaining_quantity > 0,
    )
    for field, value in (("task_id", task_id), ("stock_id", stock_id), ("processing_worker_code", worker_code),
                         ("inspection_worker_code", inspector_code), ("quality_status", quality_status)):
        if value is not None:
            statement = statement.where(getattr(StockInOperation, field) == value)
    return tuple(HeldSource(source.source_ledger_line_id, source.remaining_quantity, balance)
                 for source, balance in session.execute(statement.order_by(StockSourceBalance.source_ledger_line_id)))


def require_full_sources(sources, quantity):
    if sum(source.quantity for source in sources) != quantity:
        raise DomainError("execution_material_incomplete", "本张执行单物料已被使用或未全量到位", status_code=409)


def stock_rows(session, stock_ids):
    return {row.id: row for row in session.scalars(select(Stock).where(Stock.id.in_(set(stock_ids))))}




def inspection_action(*actions):
    return select(OperationLedger.no).where(
        OperationLedger.no == Inspection.created_ledger_no, OperationLedger.action_kind.in_(actions),
    ).correlate(Inspection).exists()


def has_inspection_action(session, number, *actions):
    return session.scalar(select(inspection_action(*actions)).select_from(Inspection).where(Inspection.no == number))


def quality_result_permission(session, binding):
    if binding.repair_no or has_inspection_action(session, binding.inspection_no, "stamp_reinspect"):
        return p.QC_REINSPECT
    return p.QC_INSPECT
