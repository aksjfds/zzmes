"""Target ORM for the new database; no engine or legacy mappings."""

from datetime import date, datetime
from decimal import Decimal

from core.schema_base import Base
from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    CheckConstraint,
    Computed,
    Date,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column


class OperationTask(Base):
    __tablename__ = "operation_task"
    __table_args__ = (
        CheckConstraint("plan_type IN ('production', 'stocking')", name="ck_operation_task_plan_type_1"),
        CheckConstraint("plan_id > 0", name="ck_operation_task_plan_id_2"),
        ForeignKeyConstraint(
            ["product_code","finishing_code","version"],
            ["product_version.product_code","product_version.finishing_code","product_version.version"],
            name="fk_operation_task_product_code_finishing_code_version",
        ),
        ForeignKeyConstraint(
            ["route_id","product_code","finishing_code","version"],
            ["product_route.id","product_route.product_code","product_route.finishing_code","product_route.version"],
            name="fk_operation_task_route_id_product_code_finishing_code_version",
        ),
        ForeignKeyConstraint(
            ["route_id","node_code","operation_node_code"],
            ["product_route_node.route_id","product_route_node.code","product_route_node.operation_node_code"],
            name="fk_operation_task_route_id_node_code_operation_node_code",
        ),
        ForeignKeyConstraint(
            ["operation_node_code","department_code"],
            ["product_operation_node.code","product_operation_node.department_code"],
            name="fk_operation_task_operation_node_code_department_code",
        ),
        ForeignKeyConstraint(
            ["preparation_qc_node_code"],
            ["product_operation_node.code"],
            name="fk_operation_task_preparation_qc_node_code",
        ),
        ForeignKeyConstraint(
            ["product_code","finishing_code","item_code","item_kind"],
            [
                "product_material.product_code",
                "product_material.finishing_code",
                "product_material.item_code",
                "product_material.item_kind",
            ],
            name="fk_operation_task_product_finishing_item_code_item_kind",
        ),
        ForeignKeyConstraint(
            ["process_set_id","product_code"],
            ["process_set.id","process_set.product_code"],
            name="fk_operation_task_process_set_id_product_code",
        ),
        UniqueConstraint(
            "id",
            "product_code",
            "finishing_code",
            "version",
            name="uq_operation_task_id_product_code_finishing_code_version",
        ),
        UniqueConstraint("id", "process_set_id", name="uq_operation_task_id_process_set_id"),
        UniqueConstraint(
            "plan_type",
            "plan_id",
            "node_code",
            "preparation_qc_node_code",
            "item_code",
            name="uq_operation_task_plan_type_plan_id_node_code_preparat_f271783d",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "task_quantity BETWEEN 1 AND 9007199254740991",
            name="ck_operation_task_task_quantity_13",
        ),
        CheckConstraint(
            "(node_code IS NOT NULL AND preparation_qc_node_code IS NULL) OR (node_code IS NULL "
            "AND plan_type = 'stocking' AND preparation_qc_node_code IS NOT NULL AND "
            "preparation_qc_node_code = operation_node_code AND department_code = 'qc')",
            name="ck_operation_task_node_code_14",
        ),
        CheckConstraint(
            "process_set_id IS NULL OR process_set_id > 0",
            name="ck_operation_task_process_set_id_15",
        ),
        Index("idx_operation_task_plan_type_plan_id_id", "plan_type", "plan_id", "id"),
        Index("idx_operation_task_department_code_due_date_id", "department_code", "due_date", "id"),
        Index("idx_operation_task_route_id_node_code", "route_id", "node_code"),
        Index(
            "idx_operation_task_process_set_id_active",
            "process_set_id",
            postgresql_where=text("process_set_id IS NOT NULL"),
        ),
        Index(
            "idx_operation_task_operation_node_code_department_code",
            "operation_node_code",
            "department_code",
        ),
        Index("idx_operation_task_product_code_reference", "product_code"),
        Index(
            "idx_operation_task_preparation_qc_node_code_reference",
            "preparation_qc_node_code",
            postgresql_where=text("preparation_qc_node_code IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    plan_type: Mapped[str] = mapped_column(Text, nullable=False)
    plan_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    route_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    node_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    preparation_qc_node_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    operation_node_code: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)
    item_kind: Mapped[str] = mapped_column(Text, nullable=False)
    item_code: Mapped[str] = mapped_column(Text, nullable=False)
    task_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    process_set_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Assignment(Base):
    __tablename__ = "assignment"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_assignment_reversed_by"),
        Index("idx_assignment_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        CheckConstraint("btrim(no) <> ''", name="ck_assignment_btrim_1"),
        ForeignKeyConstraint(["task_id"], ["operation_task.id"], name="fk_assignment_task_id"),
        ForeignKeyConstraint(
            ["process_set_id","process_code"],
            [
                "process_set_member.process_set_id",
                "process_set_member.process_code",
            ],
            name="fk_assignment_process_set_id_process_code",
        ),
        ForeignKeyConstraint(["process_code"], ["process.code"], name="fk_assignment_process_code"),
        ForeignKeyConstraint(["worker_code"], ["worker.code"], name="fk_assignment_worker_code"),
        ForeignKeyConstraint(["output_stock_id"], ["stock.id"], name="fk_assignment_output_stock_id"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_assignment_quantity_8"),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_assignment_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_assignment_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("idx_assignment_task_id_no", "task_id", "no"),
        Index("idx_assignment_worker_code_created_at_no", "worker_code", "created_at", "no"),
        Index("idx_assignment_process_code", "process_code"),
        Index("idx_assignment_output_stock_id", "output_stock_id"),
        Index(
            "idx_assignment_process_set_id_process_code",
            "process_set_id",
            "process_code",
        ),
        Index("idx_assignment_created_by_reference", "created_by"),
        Index("idx_assignment_created_ledger_no_reference", "created_ledger_no"),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    process_set_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    process_code: Mapped[str] = mapped_column(Text, nullable=False)
    worker_code: Mapped[str] = mapped_column(Text, nullable=False)
    output_stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)


class AssignmentItem(Base):
    __tablename__ = "assignment_item"
    __table_args__ = (
        ForeignKeyConstraint(["assignment_no"], ["assignment.no"], name="fk_assignment_item_assignment_no"),
        ForeignKeyConstraint(
            ["source_stock_in_operation_id"],
            ["stock_in_operation.id"],
            name="fk_assignment_item_source_stock_in_operation_id",
        ),
        UniqueConstraint("assignment_no", "line_no", name="uq_assignment_item_assignment_no_line_no"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_assignment_item_quantity_4"),
        CheckConstraint("line_no > 0", name="ck_assignment_item_line_no_5"),
        CheckConstraint(
            "unit_usage IS NULL OR unit_usage BETWEEN 1 AND 9007199254740991",
            name="ck_assignment_item_unit_usage_6",
        ),
        Index("idx_assignment_item_source_stock_in_operation_id", "source_stock_in_operation_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    assignment_no: Mapped[str] = mapped_column(Text, nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    source_stock_in_operation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    unit_usage: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Repair(Base):
    __tablename__ = "repair"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_repair_reversed_by"),
        Index("idx_repair_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        ForeignKeyConstraint(["task_id"], ["operation_task.id"], name="fk_repair_task_id"),
        Index("idx_repair_task_id", "task_id"),
        ForeignKeyConstraint(["process_code"], ["process.code"], name="fk_repair_process_code"),
        Index("idx_repair_process_code", "process_code"),
        ForeignKeyConstraint(["output_stock_id"], ["stock.id"], name="fk_repair_output_stock_id"),
        Index("idx_repair_output_stock_id", "output_stock_id"),
        Index("idx_repair_result", "source_inspection_result_no"),
        Index("uq_repair_process_result", "source_inspection_result_no", unique=True,
              postgresql_where=text("assignment_no IS NOT NULL AND reversed_by IS NULL")),
        CheckConstraint("btrim(no) <> ''", name="ck_repair_btrim_1"),
        ForeignKeyConstraint(["assignment_no"], ["assignment.no"], name="fk_repair_assignment_no"),
        ForeignKeyConstraint(
            ["source_inspection_result_no"],
            ["inspection_result.no"],
            name="fk_repair_source_inspection_result_no",
        ),
        ForeignKeyConstraint(["worker_code"], ["worker.code"], name="fk_repair_worker_code"),
        UniqueConstraint("no", "assignment_no", name="uq_repair_no_assignment_no"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_repair_quantity_7"),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_repair_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_repair_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("idx_repair_assignment_no_no", "assignment_no", "no"),
        Index("idx_repair_worker_code_created_at_no", "worker_code", "created_at", "no"),
        Index("idx_repair_created_by_reference", "created_by"),
        Index("idx_repair_created_ledger_no_reference", "created_ledger_no"),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    process_code: Mapped[str] = mapped_column(Text, nullable=False)
    output_stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    assignment_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_inspection_result_no: Mapped[str] = mapped_column(Text, nullable=False)
    worker_code: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)


class RepairItem(Base):
    __tablename__ = "repair_item"
    __table_args__ = (
        ForeignKeyConstraint(["repair_no"], ["repair.no"], name="fk_repair_item_repair_no"),
        ForeignKeyConstraint(["stock_id"], ["stock.id"], name="fk_repair_item_stock_id"),
        ForeignKeyConstraint(["source_stock_in_operation_id"], ["stock_in_operation.id"], name="fk_repair_item_source"),
        Index("idx_repair_item_source", "source_stock_in_operation_id"),
        UniqueConstraint("repair_no", "line_no", name="uq_repair_item_repair_no_line_no"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_repair_item_quantity_4"),
        CheckConstraint("line_no > 0", name="ck_repair_item_line_no_5"),
        Index("idx_repair_item_stock_id", "stock_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    repair_no: Mapped[str] = mapped_column(Text, nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_stock_in_operation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)


class ProcessingRecord(Base):
    __tablename__ = "processing_record"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_processing_record_reversed_by"),
        Index("idx_processing_record_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        ForeignKeyConstraint(["repair_no"], ["repair.no"], name="fk_processing_record_repair_no"),
        CheckConstraint("assignment_no IS NOT NULL OR repair_no IS NOT NULL", name="ck_processing_record_execution"),
        CheckConstraint("btrim(no) <> ''", name="ck_processing_record_btrim_1"),
        ForeignKeyConstraint(["assignment_no"], ["assignment.no"], name="fk_processing_record_assignment_no"),
        ForeignKeyConstraint(
            ["repair_no","assignment_no"],
            ["repair.no","repair.assignment_no"],
            name="fk_processing_record_repair_no_assignment_no",
        ),
        ForeignKeyConstraint(
            ["prior_progress_id"],
            ["stock_progress.id"],
            name="fk_processing_record_prior_progress_id",
        ),
        Index("uq_processing_record_repair_no", "repair_no", unique=True, postgresql_where=text("reversed_by IS NULL")),
        Index("idx_processing_record_repair_no_history", "repair_no"),
        CheckConstraint("actual_work_hours >= 0", name="ck_processing_record_actual_work_hours_6"),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_processing_record_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_processing_record_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index(
            "uq_processing_record_assignment_no_active",
            "assignment_no",
            unique=True,
            postgresql_where=text("repair_no IS NULL AND reversed_by IS NULL"),
        ),
        Index("idx_processing_record_assignment_no_no", "assignment_no", "no"),
        Index("idx_processing_record_prior_progress_id", "prior_progress_id"),
        Index("idx_processing_record_created_by_reference", "created_by"),
        Index("idx_processing_record_created_ledger_no_reference", "created_ledger_no"),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    assignment_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    repair_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    prior_progress_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actual_work_hours: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)


class Inspection(Base):
    __tablename__ = "inspection"
    __table_args__ = (
        CheckConstraint("(received_at IS NULL) = (received_quantity IS NULL) AND received_quantity BETWEEN 1 AND quantity", name="ck_inspection_received_quantity"),
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_inspection_reversed_by"),
        Index("idx_inspection_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        ForeignKeyConstraint(["task_id"], ["operation_task.id"], name="fk_inspection_task_id"),
        Index("idx_inspection_task_id", "task_id"),
        ForeignKeyConstraint(["stock_id"], ["stock.id"], name="fk_inspection_stock_id"),
        Index("idx_inspection_stock_id", "stock_id"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_inspection_quantity"),
        CheckConstraint(
            "(inspection_type = 'process' AND processing_record_no IS NOT NULL AND task_id = qc_task_id) OR "
            "(inspection_type = 'main' AND task_id <> qc_task_id) OR "
            "(inspection_type = 'freeze' AND task_id = qc_task_id)",
            name="ck_inspection_type",
        ),
        CheckConstraint("btrim(no) <> ''", name="ck_inspection_btrim_1"),
        ForeignKeyConstraint(
            ["processing_record_no"],
            ["processing_record.no"],
            name="fk_inspection_processing_record_no",
        ),
        ForeignKeyConstraint(["qc_task_id"], ["operation_task.id"], name="fk_inspection_qc_task_id"),
        ForeignKeyConstraint(
            ["qc_node_code","qc_department_code","inspection_workshop_code"],
            [
                "product_operation_node.code",
                "product_operation_node.department_code",
                "product_operation_node.workshop_code",
            ],
            name="fk_inspection_qc_node_code_qc_department_code_inspecti_f51d5dba",
        ),
        ForeignKeyConstraint(
            ["sent_ledger_no", "sent_by", "sent_at"],
            ["operation_ledger.no", "operation_ledger.actor_id", "operation_ledger.operated_at"],
            name="fk_inspection_sent_ledger", deferrable=True, initially="DEFERRED",
        ),
        CheckConstraint(
            "(sent_by IS NULL) = (sent_at IS NULL) AND (sent_at IS NULL) = (sent_ledger_no IS NULL) "
            "AND (sent_at IS NOT NULL OR reversed_by IS NOT NULL) "
            "AND sent_at >= created_at AND (received_at IS NULL OR (sent_at IS NOT NULL AND received_at >= sent_at))",
            name="ck_inspection_send",
        ),
        Index("idx_inspection_sent_ledger", "sent_ledger_no", postgresql_where=text("sent_ledger_no IS NOT NULL")),
        ForeignKeyConstraint(["received_by"], ["users.id"], name="fk_inspection_received_by"),
        ForeignKeyConstraint(
            ["received_ledger_no", "received_by", "received_at"],
            ["operation_ledger.no", "operation_ledger.actor_id", "operation_ledger.operated_at"],
            name="fk_inspection_received_ledger", deferrable=True, initially="DEFERRED",
        ),
        CheckConstraint(
            "(received_by IS NULL) = (received_at IS NULL) AND (received_at IS NULL) = "
            "(received_ledger_no IS NULL) AND received_at >= created_at", name="ck_inspection_receipt",
        ),
        Index("idx_inspection_received_by", "received_by", postgresql_where=text("received_by IS NOT NULL")),
        Index("idx_inspection_received_ledger", "received_ledger_no", postgresql_where=text("received_ledger_no IS NOT NULL")),
        Index("uq_inspection_processing_record_no", "processing_record_no", unique=True, postgresql_where=text("reversed_by IS NULL")),
        Index("idx_inspection_processing_record_no_history", "processing_record_no"),
        UniqueConstraint("no", "processing_record_no", name="uq_inspection_no_processing_record_no"),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_inspection_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_inspection_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("idx_inspection_qc_task_id_created_at_no", "qc_task_id", "created_at", "no"),
        Index(
            "idx_inspection_inspection_workshop_code_created_at_no",
            "inspection_workshop_code",
            "created_at",
            "no",
        ),
        Index(
            "idx_inspection_qc_node_code_qc_department_code_inspect_3d2738b4",
            "qc_node_code",
            "qc_department_code",
            "inspection_workshop_code",
        ),
        Index("idx_inspection_created_by_reference", "created_by"),
        Index("idx_inspection_created_ledger_no_reference", "created_ledger_no"),
    )

    received_quantity: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    inspection_type: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    processing_record_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    qc_task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    qc_node_code: Mapped[str] = mapped_column(Text, nullable=False)
    qc_department_code: Mapped[str] = mapped_column(Text, Computed("'qc'::TEXT", persisted=True), nullable=False)
    inspection_workshop_code: Mapped[str] = mapped_column(Text, nullable=False)
    sent_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    sent_ledger_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    received_ledger_no: Mapped[str | None] = mapped_column(Text, nullable=True)


class QualityAssignment(Base):
    __tablename__ = "quality_assignment"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_quality_assignment_reversed_by"),
        Index("idx_quality_assignment_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        CheckConstraint("btrim(no) <> ''", name="ck_quality_assignment_btrim_1"),
        ForeignKeyConstraint(["inspection_no"], ["inspection.no"], name="fk_quality_assignment_inspection_no"),
        ForeignKeyConstraint(
            ["inspector_worker_code"],
            ["worker.code"],
            name="fk_quality_assignment_inspector_worker_code",
        ),
        Index("uq_quality_assignment_inspection_no", "inspection_no", unique=True, postgresql_where=text("reversed_by IS NULL")),
        Index("idx_quality_assignment_inspection_no_history", "inspection_no"),
        UniqueConstraint("no", "inspection_no", name="uq_quality_assignment_no_inspection_no"),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_quality_assignment_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_quality_assignment_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index(
            "idx_quality_assignment_inspector_worker_code_created_at_no",
            "inspector_worker_code",
            "created_at",
            "no",
        ),
        Index("idx_quality_assignment_created_by_reference", "created_by"),
        Index("idx_quality_assignment_created_ledger_no_reference", "created_ledger_no"),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    inspection_no: Mapped[str] = mapped_column(Text, nullable=False)
    inspector_worker_code: Mapped[str] = mapped_column(Text, nullable=False)


class InspectionResult(Base):
    __tablename__ = "inspection_result"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_inspection_result_reversed_by"),
        Index("idx_inspection_result_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        ForeignKeyConstraint(["task_id"], ["operation_task.id"], name="fk_inspection_result_task_id"),
        Index("idx_inspection_result_task_id", "task_id"),
        ForeignKeyConstraint(["stock_id"], ["stock.id"], name="fk_inspection_result_stock_id"),
        Index("idx_inspection_result_stock_id", "stock_id"),
        ForeignKeyConstraint(["inspection_no"], ["inspection.no"], name="fk_inspection_result_inspection_no"),
        Index("uq_inspection_result_inspection_no", "inspection_no", unique=True, postgresql_where=text("reversed_by IS NULL")),
        Index("idx_inspection_result_inspection_no_history", "inspection_no"),
        CheckConstraint(
            "(inspection_no IS NULL AND quality_assignment_no IS NULL AND processing_record_no IS NOT NULL) OR "
            "(inspection_no IS NOT NULL AND quality_assignment_no IS NOT NULL)",
            name="ck_inspection_result_source",
        ),
        CheckConstraint("btrim(no) <> ''", name="ck_inspection_result_btrim_1"),
        ForeignKeyConstraint(
            ["processing_record_no"],
            ["processing_record.no"],
            name="fk_inspection_result_processing_record_no",
        ),
        ForeignKeyConstraint(
            ["quality_assignment_no"],
            ["quality_assignment.no"],
            name="fk_inspection_result_quality_assignment_no",
        ),
        Index("uq_inspection_result_processing_record_no", "processing_record_no", unique=True, postgresql_where=text("reversed_by IS NULL")),
        Index("idx_inspection_result_processing_record_no_history", "processing_record_no"),
        Index("uq_inspection_result_quality_assignment_no", "quality_assignment_no", unique=True, postgresql_where=text("reversed_by IS NULL")),
        Index("idx_inspection_result_quality_assignment_no_history", "quality_assignment_no"),
        CheckConstraint(
            "passed_quantity BETWEEN 0 AND 9007199254740991",
            name="ck_inspection_result_passed_quantity_6",
        ),
        CheckConstraint(
            "repair_quantity BETWEEN 0 AND 9007199254740991",
            name="ck_inspection_result_repair_quantity_7",
        ),
        CheckConstraint(
            "scrap_quantity BETWEEN 0 AND 9007199254740991",
            name="ck_inspection_result_scrap_quantity_8",
        ),
        CheckConstraint(
            "lost_quantity BETWEEN 0 AND 9007199254740991",
            name="ck_inspection_result_lost_quantity_9",
        ),
        CheckConstraint(
            "passed_quantity::NUMERIC + repair_quantity + scrap_quantity + lost_quantity BETWEEN 1 "
            "AND 9007199254740991",
            name="ck_inspection_result_passed_quantity_10",
        ),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_inspection_result_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_inspection_result_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("idx_inspection_result_created_by_reference", "created_by"),
        Index("idx_inspection_result_created_ledger_no_reference", "created_ledger_no"),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    inspection_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    processing_record_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_assignment_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    passed_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    repair_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    scrap_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    lost_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))


class InspectionResultOutput(Base):
    __tablename__ = "inspection_result_output"
    __table_args__ = (
        ForeignKeyConstraint(
            ["inspection_result_no"],
            ["inspection_result.no"],
            name="fk_inspection_result_output_inspection_result_no",
        ),
        ForeignKeyConstraint(
            ["ledger_line_id"],
            ["operation_ledger_line.id"],
            name="fk_inspection_result_output_ledger_line_id",
        ),
        UniqueConstraint("ledger_line_id", name="uq_inspection_result_output_ledger_line_id"),
        CheckConstraint(
            "result_type IN ('passed', 'repair', 'scrap')",
            name="ck_inspection_result_output_result_type_4",
        ),
        Index(
            "idx_inspection_result_output_inspection_result_no_resu_e0b45e2f",
            "inspection_result_no",
            "result_type",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    inspection_result_no: Mapped[str] = mapped_column(Text, nullable=False)
    result_type: Mapped[str] = mapped_column(Text, nullable=False)
    ledger_line_id: Mapped[int] = mapped_column(BigInteger, nullable=False)


class RepairSource(Base):
    __tablename__ = "repair_source"
    __table_args__ = (
        ForeignKeyConstraint(["repair_no"], ["repair.no"], name="fk_repair_source_repair_no"),
        ForeignKeyConstraint(
            ["source_stock_in_operation_id"],
            ["stock_in_operation.id"],
            name="fk_repair_source_source_stock_in_operation_id",
        ),
        UniqueConstraint("repair_no", "line_no", name="uq_repair_source_repair_no_line_no"),
        CheckConstraint("line_no > 0", name="ck_repair_source_line_no_4"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_repair_source_quantity_5"),
        Index("idx_repair_source_source_stock_in_operation_id", "source_stock_in_operation_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    repair_no: Mapped[str] = mapped_column(Text, nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    source_stock_in_operation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)


class InspectionSource(Base):
    __tablename__ = "inspection_source"
    __table_args__ = (
        ForeignKeyConstraint(
            ["inspection_no"],
            ["inspection.no"],
            name="fk_inspection_source_inspection_no",
        ),
        ForeignKeyConstraint(
            ["source_ledger_line_id"],
            ["operation_ledger_line.id"],
            name="fk_inspection_source_source_ledger_line_id",
        ),
        Index("idx_inspection_source_source_ledger_line_id", "source_ledger_line_id"),
        ForeignKeyConstraint(
            ["stock_in_operation_id"],
            ["stock_in_operation.id"],
            name="fk_inspection_source_stock_in_operation_id",
        ),
        Index("idx_inspection_source_stock_in_operation_id", "stock_in_operation_id"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_inspection_source_quantity"),
    )

    inspection_no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    source_ledger_line_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, nullable=False)
    stock_in_operation_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
