"""Actual execution roots and their live, explicitly attributable material sources."""

from dataclasses import dataclass

from domain.material_posting import SourceRef
from sqlalchemy import select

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
    MaterialHandoff,
    MaterialHandoffLine,
    Stock,
    StockInOperation,
    StockSourceBalance,
)
from modules.planning.persistence_rebuilt_ledger import OperationLedgerLine
from modules.planning.rebuilt_operation_locks import DocumentKey
from modules.planning.rebuilt_stock_keys import BalanceRef, OperationKey


@dataclass(frozen=True, slots=True)
class ExecutionBinding:
    task_id: int
    assignment_no: str
    repair_no: str | None
    processing_record_no: str | None
    inspection_no: str | None
    quality_assignment_no: str | None
    result_no: str | None
    handoff_no: str | None
    task_ids: tuple[int, ...]
    documents: tuple[DocumentKey, ...]


@dataclass(frozen=True, slots=True)
class HeldSource:
    source_ledger_line_id: int | SourceRef
    quantity: int
    balance: object

    @property
    def ref(self):
        return BalanceRef("operation", self.balance.id) if hasattr(self.balance, "id") else self.balance

    @property
    def source(self):
        return (self.source_ledger_line_id if isinstance(self.source_ledger_line_id, SourceRef)
                else SourceRef(ledger_line_id=self.source_ledger_line_id))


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
              "result_no": InspectionResult, "handoff_no": MaterialHandoff}
    row = found(session, models[kind], number)
    assignment = repair = record = inspection = quality = result = handoff = None
    if kind == "handoff_no":
        handoff = row
        if row.handoff_type == "inspection":
            inspection = session.scalar(select(Inspection).where(Inspection.handoff_no == number))
            if inspection is None:
                raise DomainError("execution_inspection_missing", "送检交接缺少实际送检单")
        else:
            if row.handoff_type not in {"passed_transfer", "repair_transfer"}:
                raise DomainError("execution_handoff_invalid", "此入口只处理QC与生产之间的直接交接")
            result_ids = set(session.scalars(select(MaterialHandoffLine.inspection_result_no).where(
                MaterialHandoffLine.handoff_no == number,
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
        record = found(session, ProcessingRecord, result.processing_record_no)
    if quality is not None:
        inspection = found(session, Inspection, quality.inspection_no)
    if inspection is not None:
        record = found(session, ProcessingRecord, inspection.processing_record_no)
    if record is not None:
        assignment = found(session, Assignment, record.assignment_no)
        repair = found(session, Repair, record.repair_no) if record.repair_no else None
    if repair is not None and assignment is None:
        assignment = found(session, Assignment, repair.assignment_no)
    if record is None:
        statement = select(ProcessingRecord).where(ProcessingRecord.assignment_no == assignment.no)
        statement = statement.where(ProcessingRecord.repair_no == repair.no) if repair else statement.where(
            ProcessingRecord.repair_no.is_(None),
        )
        record = session.scalar(statement)
    if record is not None:
        inspection = inspection or session.scalar(select(Inspection).where(Inspection.processing_record_no == record.no))
        result = result or session.scalar(select(InspectionResult).where(InspectionResult.processing_record_no == record.no))
    if inspection is not None:
        quality = quality or session.scalar(select(QualityAssignment).where(QualityAssignment.inspection_no == inspection.no))
        handoff = handoff or found(session, MaterialHandoff, inspection.handoff_no)
    task_ids = {assignment.task_id}
    if inspection is not None:
        task_ids.add(inspection.qc_task_id)
    values = [("assignment", assignment), ("repair", repair), ("processing_record", record),
              ("inspection", inspection), ("quality_assignment", quality), ("inspection_result", result),
              ("material_handoff", handoff)]
    return ExecutionBinding(
        assignment.task_id, assignment.no, repair.no if repair else None, record.no if record else None,
        inspection.no if inspection else None, quality.no if quality else None,
        result.no if result else None, handoff.no if handoff else None, tuple(sorted(task_ids)),
        tuple(DocumentKey(name, item.no) for name, item in values if item is not None),
    )


def execution_rows(session, binding):
    assignment = found(session, Assignment, binding.assignment_no)
    repair = found(session, Repair, binding.repair_no) if binding.repair_no else None
    task = found(session, OperationTask, assignment.task_id)
    return assignment, repair, task


def execution_quantity(assignment, repair):
    return repair.quantity if repair is not None else assignment.quantity


def fact_values(journal, actor):
    return {"created_by": actor.actor_id, "created_at": journal.operated_at, "created_ledger_no": journal.no}


def operation_key(row, **changes):
    fields = {name: getattr(row, name) for name in OperationKey.__dataclass_fields__}
    fields.update(changes)
    return OperationKey(**fields)


def selected_sources(session, selections):
    ids = [item.source_ledger_line_id for item in selections]
    if not ids or len(set(ids)) != len(ids):
        raise DomainError("execution_sources_required", "请选择不重复的实际物料来源")
    rows = {source.source_ledger_line_id: (source, balance) for source, balance in session.execute(
        select(StockSourceBalance, StockInOperation).select_from(StockSourceBalance).join(
            StockInOperation, StockInOperation.id == StockSourceBalance.stock_in_operation_id,
        ).where(StockSourceBalance.source_ledger_line_id.in_(ids))
    )}
    if rows.keys() != set(ids):
        raise DomainError("execution_sources_invalid", "选定来源不是有效的工序内物料")
    result = []
    for selection in selections:
        source, balance = rows[selection.source_ledger_line_id]
        if balance.id != selection.stock_in_operation_id or selection.quantity > source.remaining_quantity:
            raise DomainError("execution_source_quantity_invalid", "实际来源余额或数量已变化", status_code=409)
        result.append(HeldSource(source.source_ledger_line_id, selection.quantity, balance))
    return tuple(result)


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


