"""Target ORM for the new database; no engine or legacy mappings."""

from datetime import datetime

from schema_base import Base
from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    CheckConstraint,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column


class WarehouseBin(Base):
    __tablename__ = "warehouse_bin"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_warehouse_bin_btrim_1"),
        ForeignKeyConstraint(
            ["department_code"],
            ["department.code"],
            name="fk_warehouse_bin_department_code",
        ),
        UniqueConstraint("code", "department_code", name="uq_warehouse_bin_code_department_code"),
        Index("idx_warehouse_bin_department_code_code", "department_code", "code"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)


class Stock(Base):
    __tablename__ = "stock"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_code","version","edition"],
            ["product_edition.product_code","product_edition.version","product_edition.edition"],
            name="fk_stock_product_code_version_edition",
        ),
        ForeignKeyConstraint(
            ["product_code","version","item_code"],
            ["product_material.product_code","product_material.version","product_material.item_code"],
            name="fk_stock_product_code_version_item_code",
        ),
        UniqueConstraint(
            "product_code",
            "version",
            "edition",
            "item_code",
            name="uq_stock_product_code_version_edition_item_code",
        ),
        UniqueConstraint(
            "id",
            "product_code",
            "version",
            "edition",
            name="uq_stock_id_product_code_version_edition",
        ),
        CheckConstraint("quantity BETWEEN 0 AND 9007199254740991", name="ck_stock_quantity_5"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    edition: Mapped[str] = mapped_column(Text, nullable=False)
    item_code: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))


class StockProgress(Base):
    __tablename__ = "stock_progress"
    __table_args__ = (
        ForeignKeyConstraint(["stock_id"], ["stock.id"], name="fk_stock_progress_stock_id"),
        ForeignKeyConstraint(["route_id"], ["product_route.id"], name="fk_stock_progress_route_id"),
        ForeignKeyConstraint(
            ["process_task_id"],
            ["operation_task.id"],
            name="fk_stock_progress_process_task_id",
        ),
        ForeignKeyConstraint(
            ["route_id","entry_node_code"],
            ["product_route_node.route_id","product_route_node.code"],
            name="fk_stock_progress_route_id_entry_node_code",
        ),
        ForeignKeyConstraint(
            ["route_id","preparation_first_node_code"],
            ["product_route_node.route_id","product_route_node.code"],
            name="fk_stock_progress_route_id_preparation_first_node_code",
        ),
        UniqueConstraint("id", "stock_id", name="uq_stock_progress_id_stock_id"),
        UniqueConstraint("id", "route_id", name="uq_stock_progress_id_route_id"),
        UniqueConstraint("id", "process_task_id", name="uq_stock_progress_id_process_task_id"),
        CheckConstraint("octet_length(content_digest) = 32", name="ck_stock_progress_octet_length_9"),
        CheckConstraint(
            "num_nonnulls(entry_node_code, preparation_first_node_code) <= 1",
            name="ck_stock_progress_num_nonnulls_10",
        ),
        CheckConstraint(
            "(entry_point_code IS NOT NULL) = (num_nonnulls(entry_node_code, "
            "preparation_first_node_code) = 1)",
            name="ck_stock_progress_entry_point_code_11",
        ),
        Index("idx_stock_progress_stock_id_content_digest", "stock_id", "content_digest"),
        Index(
            "idx_stock_progress_process_task_id_active",
            "process_task_id",
            postgresql_where=text("process_task_id IS NOT NULL"),
        ),
        Index(
            "idx_stock_progress_route_id_entry_node_code_active",
            "route_id",
            "entry_node_code",
            postgresql_where=text("entry_node_code IS NOT NULL"),
        ),
        Index(
            "idx_stock_progress_route_id_preparation_first_node_code_active",
            "route_id",
            "preparation_first_node_code",
            postgresql_where=text("preparation_first_node_code IS NOT NULL"),
        ),
        Index("idx_stock_progress_route_id_reference", "route_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    route_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    process_task_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    entry_point_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_node_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    preparation_first_node_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_digest: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class StockProgressOperation(Base):
    __tablename__ = "stock_progress_operation"
    __table_args__ = (
        ForeignKeyConstraint(
            ["progress_id","route_id"],
            ["stock_progress.id","stock_progress.route_id"],
            name="fk_stock_progress_operation_progress_id_route_id",
        ),
        ForeignKeyConstraint(
            ["route_id","node_code"],
            ["product_route_node.route_id","product_route_node.code"],
            name="fk_stock_progress_operation_route_id_node_code",
        ),
        Index("idx_stock_progress_operation_route_id_node_code", "route_id", "node_code"),
    )

    progress_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, nullable=False)
    route_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, nullable=False)
    node_code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)


class StockProgressProcess(Base):
    __tablename__ = "stock_progress_process"
    __table_args__ = (
        ForeignKeyConstraint(
            ["progress_id","task_id"],
            ["stock_progress.id","stock_progress.process_task_id"],
            name="fk_stock_progress_process_progress_id_task_id",
        ),
        ForeignKeyConstraint(
            ["process_code"],
            ["process.code"],
            name="fk_stock_progress_process_process_code",
        ),
        UniqueConstraint(
            "progress_id",
            "process_code",
            name="uq_stock_progress_process_progress_id_process_code",
            postgresql_nulls_not_distinct=True,
        ),
        Index("idx_stock_progress_process_task_id", "task_id"),
        Index("idx_stock_progress_process_process_code", "process_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    progress_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    process_code: Mapped[str] = mapped_column(Text, nullable=False)


class StockInOperation(Base):
    __tablename__ = "stock_in_operation"
    __table_args__ = (
        ForeignKeyConstraint(["stock_id"], ["stock.id"], name="fk_stock_in_operation_stock_id"),
        ForeignKeyConstraint(["task_id"], ["operation_task.id"], name="fk_stock_in_operation_task_id"),
        ForeignKeyConstraint(
            ["department_code"],
            ["department.code"],
            name="fk_stock_in_operation_department_code",
        ),
        ForeignKeyConstraint(
            ["progress_id","stock_id"],
            ["stock_progress.id","stock_progress.stock_id"],
            name="fk_stock_in_operation_progress_id_stock_id",
        ),
        ForeignKeyConstraint(
            ["processing_worker_code"],
            ["worker.code"],
            name="fk_stock_in_operation_processing_worker_code",
        ),
        ForeignKeyConstraint(
            ["inspection_worker_code"],
            ["worker.code"],
            name="fk_stock_in_operation_inspection_worker_code",
        ),
        UniqueConstraint("id", "stock_id", name="uq_stock_in_operation_id_stock_id"),
        UniqueConstraint(
            "stock_id",
            "task_id",
            "department_code",
            "progress_id",
            "processing_worker_code",
            "inspection_worker_code",
            "work_status",
            "quality_status",
            name="uq_stock_in_operation_stock_id_task_id_department_code_a50884d0",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("quantity BETWEEN 0 AND 9007199254740991", name="ck_stock_in_operation_quantity_9"),
        CheckConstraint(
            "reserved_quantity BETWEEN 0 AND quantity",
            name="ck_stock_in_operation_reserved_quantity_10",
        ),
        CheckConstraint(
            "num_nonnulls(processing_worker_code, inspection_worker_code) <= 1",
            name="ck_stock_in_operation_num_nonnulls_11",
        ),
        CheckConstraint(
            "work_status IN ('idle', 'processing', 'pending_inspection', 'inspecting', "
            "'pending_repair', 'pending_transfer', 'pending_handoff', 'pending_scrap')",
            name="ck_stock_in_operation_work_status_13",
        ),
        CheckConstraint(
            "quality_status IN ('unclassified', 'passed', 'repair', 'scrap')",
            name="ck_stock_in_operation_quality_status_14",
        ),
        Index(
            "idx_stock_in_operation_department_code_work_status_tas_50865426",
            "department_code",
            "work_status",
            "task_id",
            "id",
            postgresql_where=text("quantity > 0"),
        ),
        Index(
            "idx_stock_in_operation_processing_worker_code_id_active",
            "processing_worker_code",
            "id",
            postgresql_where=text("processing_worker_code IS NOT NULL AND quantity > 0"),
        ),
        Index(
            "idx_stock_in_operation_inspection_worker_code_id_active",
            "inspection_worker_code",
            "id",
            postgresql_where=text("inspection_worker_code IS NOT NULL AND quantity > 0"),
        ),
        Index("idx_stock_in_operation_task_id_id", "task_id", "id"),
        Index("idx_stock_in_operation_progress_id_stock_id", "progress_id", "stock_id"),
        Index("idx_stock_in_operation_department_code_reference", "department_code"),
        Index(
            "idx_stock_in_operation_processing_worker_code_reference",
            "processing_worker_code",
            postgresql_where=text("processing_worker_code IS NOT NULL"),
        ),
        Index(
            "idx_stock_in_operation_inspection_worker_code_reference",
            "inspection_worker_code",
            postgresql_where=text("inspection_worker_code IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)
    progress_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    processing_worker_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    inspection_worker_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    work_status: Mapped[str] = mapped_column(Text, nullable=False)
    quality_status: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    reserved_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))


class StockInWarehouse(Base):
    __tablename__ = "stock_in_warehouse"
    __table_args__ = (
        ForeignKeyConstraint(["stock_id"], ["stock.id"], name="fk_stock_in_warehouse_stock_id"),
        ForeignKeyConstraint(
            ["warehouse_code"],
            ["warehouse_bin.code"],
            name="fk_stock_in_warehouse_warehouse_code",
        ),
        ForeignKeyConstraint(
            ["progress_id","stock_id"],
            ["stock_progress.id","stock_progress.stock_id"],
            name="fk_stock_in_warehouse_progress_id_stock_id",
        ),
        UniqueConstraint("id", "stock_id", name="uq_stock_in_warehouse_id_stock_id"),
        UniqueConstraint(
            "stock_id",
            "warehouse_code",
            "progress_id",
            "quality_status",
            name="uq_stock_in_warehouse_stock_id_warehouse_code_progress_7da9beec",
        ),
        CheckConstraint("quantity BETWEEN 0 AND 9007199254740991", name="ck_stock_in_warehouse_quantity_6"),
        CheckConstraint(
            "reserved_quantity BETWEEN 0 AND quantity",
            name="ck_stock_in_warehouse_reserved_quantity_7",
        ),
        CheckConstraint(
            "quality_status IN ('unclassified', 'passed', 'repair', 'scrap')",
            name="ck_stock_in_warehouse_quality_status_8",
        ),
        Index(
            "idx_stock_in_warehouse_warehouse_code_stock_id_id_active",
            "warehouse_code",
            "stock_id",
            "id",
            postgresql_where=text("quantity > 0"),
        ),
        Index("idx_stock_in_warehouse_progress_id_stock_id", "progress_id", "stock_id"),
        Index("idx_stock_in_warehouse_warehouse_code_reference", "warehouse_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    warehouse_code: Mapped[str] = mapped_column(Text, nullable=False)
    progress_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quality_status: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    reserved_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))


class StockInTransit(Base):
    __tablename__ = "stock_in_transit"
    __table_args__ = (
        ForeignKeyConstraint(
            ["move_line_id"],
            ["material_move_line.id"],
            name="fk_stock_in_transit_move_line_id",
        ),
        ForeignKeyConstraint(["stock_id"], ["stock.id"], name="fk_stock_in_transit_stock_id"),
        ForeignKeyConstraint(
            ["source_task_id"],
            ["operation_task.id"],
            name="fk_stock_in_transit_source_task_id",
        ),
        ForeignKeyConstraint(
            ["target_task_id"],
            ["operation_task.id"],
            name="fk_stock_in_transit_target_task_id",
        ),
        ForeignKeyConstraint(
            ["source_warehouse_code"],
            ["warehouse_bin.code"],
            name="fk_stock_in_transit_source_warehouse_code",
        ),
        ForeignKeyConstraint(
            ["target_warehouse_code"],
            ["warehouse_bin.code"],
            name="fk_stock_in_transit_target_warehouse_code",
        ),
        ForeignKeyConstraint(
            ["progress_id","stock_id"],
            ["stock_progress.id","stock_progress.stock_id"],
            name="fk_stock_in_transit_progress_id_stock_id",
        ),
        UniqueConstraint("move_line_id", name="uq_stock_in_transit_move_line_id"),
        UniqueConstraint("id", "stock_id", name="uq_stock_in_transit_id_stock_id"),
        CheckConstraint("quantity BETWEEN 0 AND 9007199254740991", name="ck_stock_in_transit_quantity_10"),
        CheckConstraint(
            "(source_location_type = 'operation' AND source_task_id IS NOT NULL AND "
            "source_warehouse_code IS NULL) OR (source_location_type = 'warehouse' AND "
            "source_warehouse_code IS NOT NULL AND source_task_id IS NULL)",
            name="ck_stock_in_transit_source_location_type_11",
        ),
        CheckConstraint(
            "(target_location_type = 'operation' AND target_task_id IS NOT NULL AND "
            "target_warehouse_code IS NULL) OR (target_location_type = 'warehouse' AND "
            "target_warehouse_code IS NOT NULL AND target_task_id IS NULL)",
            name="ck_stock_in_transit_target_location_type_12",
        ),
        CheckConstraint(
            "quality_status IN ('unclassified', 'passed', 'repair', 'scrap')",
            name="ck_stock_in_transit_quality_status_15",
        ),
        Index(
            "idx_stock_in_transit_target_task_id_id_active",
            "target_task_id",
            "id",
            postgresql_where=text("quantity > 0 AND target_task_id IS NOT NULL"),
        ),
        Index(
            "idx_stock_in_transit_target_warehouse_code_id_active",
            "target_warehouse_code",
            "id",
            postgresql_where=text("quantity > 0 AND target_warehouse_code IS NOT NULL"),
        ),
        Index(
            "idx_stock_in_transit_source_task_id_active",
            "source_task_id",
            postgresql_where=text("source_task_id IS NOT NULL"),
        ),
        Index(
            "idx_stock_in_transit_source_warehouse_code_active",
            "source_warehouse_code",
            postgresql_where=text("source_warehouse_code IS NOT NULL"),
        ),
        Index("idx_stock_in_transit_progress_id_stock_id", "progress_id", "stock_id"),
        Index("idx_stock_in_transit_stock_id_id", "stock_id", "id"),
        Index(
            "idx_stock_in_transit_target_task_id_reference",
            "target_task_id",
            postgresql_where=text("target_task_id IS NOT NULL"),
        ),
        Index(
            "idx_stock_in_transit_target_warehouse_code_reference",
            "target_warehouse_code",
            postgresql_where=text("target_warehouse_code IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    move_line_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_location_type: Mapped[str] = mapped_column(Text, nullable=False)
    source_task_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    source_warehouse_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_location_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_task_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    target_warehouse_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quality_status: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))


class MaterialRequest(Base):
    __tablename__ = "material_request"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_material_request_reversed_by"),
        Index("idx_material_request_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        CheckConstraint("btrim(no) <> ''", name="ck_material_request_btrim_1"),
        ForeignKeyConstraint(
            ["warehouse_code"],
            ["warehouse_bin.code"],
            name="fk_material_request_warehouse_code",
        ),
        ForeignKeyConstraint(
            ["target_task_id"],
            ["operation_task.id"],
            name="fk_material_request_target_task_id",
        ),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_material_request_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_material_request_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("idx_material_request_warehouse_code_created_at_no", "warehouse_code", "created_at", "no"),
        Index("idx_material_request_target_task_id_created_at_no", "target_task_id", "created_at", "no"),
        Index("idx_material_request_created_by_reference", "created_by"),
        Index("idx_material_request_created_ledger_no_reference", "created_ledger_no"),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    warehouse_code: Mapped[str] = mapped_column(Text, nullable=False)
    target_task_id: Mapped[int] = mapped_column(BigInteger, nullable=False)


class MaterialRequestItem(Base):
    __tablename__ = "material_request_item"
    __table_args__ = (
        ForeignKeyConstraint(
            ["request_no"],
            ["material_request.no"],
            name="fk_material_request_item_request_no",
        ),
        ForeignKeyConstraint(
            ["stock_in_warehouse_id"],
            ["stock_in_warehouse.id"],
            name="fk_material_request_item_stock_in_warehouse_id",
        ),
        UniqueConstraint("request_no", "line_no", name="uq_material_request_item_request_no_line_no"),
        UniqueConstraint("id", "request_no", name="uq_material_request_item_id_request_no"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_material_request_item_quantity_5"),
        CheckConstraint("line_no > 0", name="ck_material_request_item_line_no_6"),
        Index("idx_material_request_item_stock_in_warehouse_id", "stock_in_warehouse_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    request_no: Mapped[str] = mapped_column(Text, nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_in_warehouse_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)


class MaterialMove(Base):
    __tablename__ = "material_move"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_material_move_reversed_by"),
        Index("idx_material_move_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        CheckConstraint("btrim(no) <> ''", name="ck_material_move_btrim_1"),
        ForeignKeyConstraint(["request_no"], ["material_request.no"], name="fk_material_move_request_no"),
        ForeignKeyConstraint(
            ["from_department_code"],
            ["department.code"],
            name="fk_material_move_from_department_code",
        ),
        ForeignKeyConstraint(
            ["to_department_code"],
            ["department.code"],
            name="fk_material_move_to_department_code",
        ),
        ForeignKeyConstraint(
            ["sent_ledger_no", "sent_by", "sent_at"],
            ["operation_ledger.no", "operation_ledger.actor_id", "operation_ledger.operated_at"],
            name="fk_material_move_sent_ledger", deferrable=True, initially="DEFERRED",
        ),
        CheckConstraint(
            "(sent_by IS NULL) = (sent_at IS NULL) AND (sent_at IS NULL) = (sent_ledger_no IS NULL) "
            "AND sent_at >= created_at AND (received_at IS NULL OR (sent_at IS NOT NULL AND received_at >= sent_at))",
            name="ck_material_move_send",
        ),
        Index("idx_material_move_sent_ledger", "sent_ledger_no", postgresql_where=text("sent_ledger_no IS NOT NULL")),
        ForeignKeyConstraint(["received_by"], ["users.id"], name="fk_material_move_received_by"),
        Index("uq_material_move_request_no", "request_no", unique=True, postgresql_where=text("reversed_by IS NULL")),
        Index("idx_material_move_request_no_history", "request_no"),
        CheckConstraint(
            "move_type IN ('requisition', 'passed_transfer', 'repair_transfer', "
            "'operation_transfer', 'warehouse_in', 'scrap_in')",
            name="ck_material_move_move_type_8",
        ),
        CheckConstraint(
            "(received_by IS NULL) = (received_at IS NULL) AND (received_at IS NULL) = "
            "(received_ledger_no IS NULL)",
            name="ck_material_move_received_by_11",
        ),
        CheckConstraint(
            "(move_type = 'requisition') = (request_no IS NOT NULL)",
            name="ck_material_move_move_type_14",
        ),
        CheckConstraint(
            "received_at >= created_at",
            name="ck_material_move_received_at_15",
        ),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_material_move_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_material_move_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["received_ledger_no","received_by","received_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_material_move_received_ledger_no_received_by_received_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index(
            "idx_material_move_from_department_code_created_at_no_active",
            "from_department_code",
            "created_at",
            "no",
            postgresql_where=text("received_at IS NULL"),
        ),
        Index(
            "idx_material_move_to_department_code_created_at_no_active",
            "to_department_code",
            "created_at",
            "no",
            postgresql_where=text("received_at IS NULL"),
        ),
        Index("idx_material_move_from_department_code_reference", "from_department_code"),
        Index("idx_material_move_to_department_code_reference", "to_department_code"),
        Index(
            "idx_material_move_received_by_reference",
            "received_by",
            postgresql_where=text("received_by IS NOT NULL"),
        ),
        Index("idx_material_move_created_by_reference", "created_by"),
        Index("idx_material_move_created_ledger_no_reference", "created_ledger_no"),
        Index(
            "idx_material_move_received_ledger_no_reference",
            "received_ledger_no",
            postgresql_where=text("received_ledger_no IS NOT NULL"),
        ),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    move_type: Mapped[str] = mapped_column(Text, nullable=False)
    request_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    from_department_code: Mapped[str] = mapped_column(Text, nullable=False)
    to_department_code: Mapped[str] = mapped_column(Text, nullable=False)
    sent_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    sent_ledger_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    received_ledger_no: Mapped[str | None] = mapped_column(Text, nullable=True)


class MaterialMoveLine(Base):
    __tablename__ = "material_move_line"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_material_move_line_reversed_by"),
        Index("idx_material_move_line_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        ForeignKeyConstraint(
            ["move_no"],
            ["material_move.no"],
            name="fk_material_move_line_move_no",
        ),
        ForeignKeyConstraint(["stock_id"], ["stock.id"], name="fk_material_move_line_stock_id"),
        ForeignKeyConstraint(["target_stock_id"], ["stock.id"], name="fk_move_line_target_stock"),
        ForeignKeyConstraint(
            ["source_stock_in_operation_id","stock_id"],
            ["stock_in_operation.id","stock_in_operation.stock_id"],
            name="fk_material_move_line_source_stock_in_operation_id_stock_id",
        ),
        ForeignKeyConstraint(
            ["source_stock_in_warehouse_id","stock_id"],
            ["stock_in_warehouse.id","stock_in_warehouse.stock_id"],
            name="fk_material_move_line_source_stock_in_warehouse_id_stock_id",
        ),
        ForeignKeyConstraint(
            ["target_task_id"],
            ["operation_task.id"],
            name="fk_material_move_line_target_task_id",
        ),
        ForeignKeyConstraint(
            ["target_warehouse_code"],
            ["warehouse_bin.code"],
            name="fk_material_move_line_target_warehouse_code",
        ),
        ForeignKeyConstraint(
            ["target_progress_id", "target_stock_id"],
            ["stock_progress.id","stock_progress.stock_id"],
            name="fk_move_line_target_progress_stock",
        ),
        ForeignKeyConstraint(
            ["request_item_id"],
            ["material_request_item.id"],
            name="fk_material_move_line_request_item_id",
        ),
        ForeignKeyConstraint(
            ["inspection_result_no"],
            ["inspection_result.no"],
            name="fk_material_move_line_inspection_result_no",
        ),
        UniqueConstraint("move_no", "line_no", name="uq_material_move_line_move_no_line_no"),
        Index("uq_material_move_line_request_item_id", "request_item_id", unique=True, postgresql_where=text("reversed_by IS NULL")),
        Index("idx_material_move_line_request_item_id_history", "request_item_id"),
        CheckConstraint(
            "quantity BETWEEN 1 AND 9007199254740991",
            name="ck_material_move_line_quantity_12",
        ),
        CheckConstraint("line_no > 0", name="ck_material_move_line_line_no_13"),
        CheckConstraint(
            "num_nonnulls(source_stock_in_operation_id, source_stock_in_warehouse_id) = 1",
            name="ck_material_move_line_num_nonnulls_14",
        ),
        CheckConstraint(
            "num_nonnulls(target_task_id, target_warehouse_code) = 1",
            name="ck_material_move_line_num_nonnulls_15",
        ),
        CheckConstraint(
            "(inspection_result_no IS NULL) = (result_type IS NULL)",
            name="ck_material_move_line_inspection_result_no_17",
        ),
        CheckConstraint(
            "result_type IN ('passed', 'repair', 'scrap')",
            name="ck_material_move_line_result_type_18",
        ),
        Index(
            "idx_material_move_line_source_stock_in_operation_id_active",
            "source_stock_in_operation_id",
            postgresql_where=text("source_stock_in_operation_id IS NOT NULL"),
        ),
        Index(
            "idx_material_move_line_source_stock_in_warehouse_id_active",
            "source_stock_in_warehouse_id",
            postgresql_where=text("source_stock_in_warehouse_id IS NOT NULL"),
        ),
        Index(
            "idx_material_move_line_target_task_id_active",
            "target_task_id",
            postgresql_where=text("target_task_id IS NOT NULL"),
        ),
        Index(
            "idx_material_move_line_target_warehouse_code_active",
            "target_warehouse_code",
            postgresql_where=text("target_warehouse_code IS NOT NULL"),
        ),
        Index("idx_move_line_target_progress_stock", "target_progress_id", "target_stock_id"),
        Index("idx_move_line_target_stock", "target_stock_id"),
        Index(
            "idx_material_move_line_inspection_result_no_result__90579c8b",
            "inspection_result_no",
            "result_type",
            postgresql_where=text("inspection_result_no IS NOT NULL"),
        ),
        Index("idx_material_move_line_stock_id", "stock_id"),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    move_no: Mapped[str] = mapped_column(Text, nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    target_stock_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_stock_in_operation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    source_stock_in_warehouse_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    target_task_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    target_warehouse_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_progress_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    request_item_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    inspection_result_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_type: Mapped[str | None] = mapped_column(Text, nullable=True)


class StockReservation(Base):
    __tablename__ = "stock_reservation"
    __table_args__ = (
        ForeignKeyConstraint(["inspection_no"], ["inspection.no"], name="fk_stock_reservation_inspection"),
        UniqueConstraint("inspection_no", "source_ledger_line_id", name="uq_stock_reservation_inspection_source"),
        CheckConstraint("num_nonnulls(move_line_id, inspection_no) = 1", name="ck_stock_reservation_owner"),
        ForeignKeyConstraint(
            ["move_line_id"],
            ["material_move_line.id"],
            name="fk_stock_reservation_move_line_id",
        ),
        ForeignKeyConstraint(
            ["source_ledger_line_id"],
            ["operation_ledger_line.id"],
            name="fk_stock_reservation_source_ledger_line_id",
        ),
        UniqueConstraint(
            "move_line_id",
            "source_ledger_line_id",
            name="uq_stock_reservation_move_line_id_source_ledger_line_id",
        ),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_stock_reservation_quantity_4"),
        CheckConstraint("released_at >= reserved_at", name="ck_stock_reservation_released_at_5"),
        Index(
            "idx_stock_reservation_source_ledger_line_id_id_active",
            "source_ledger_line_id",
            "id",
            postgresql_where=text("released_at IS NULL"),
        ),
        Index("idx_stock_reservation_source_ledger_line_id_reference", "source_ledger_line_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    move_line_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    inspection_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_ledger_line_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reserved_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    released_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)


class SalesShipment(Base):
    __tablename__ = "sales_shipment"
    __table_args__ = (
        ForeignKeyConstraint(["reversed_by"], ["operation_reversal.reversal_ledger_no"], name="fk_sales_shipment_reversed_by"),
        Index("idx_sales_shipment_reversed_by", "reversed_by", postgresql_where=text("reversed_by IS NOT NULL")),
        CheckConstraint("btrim(no) <> ''", name="ck_sales_shipment_btrim_1"),
        ForeignKeyConstraint(
            ["order_no","customer_code"],
            ["customer_order.no","customer_order.customer_code"],
            name="fk_sales_shipment_order_no_customer_code",
        ),
        ForeignKeyConstraint(["confirmed_by"], ["users.id"], name="fk_sales_shipment_confirmed_by"),
        ForeignKeyConstraint(["dispatched_by"], ["users.id"], name="fk_sales_shipment_dispatched_by"),
        UniqueConstraint("no", "order_no", name="uq_sales_shipment_no_order_no"),
        CheckConstraint("btrim(sender_name) <> ''", name="ck_sales_shipment_btrim_6"),
        CheckConstraint(
            "(confirmed_by IS NULL) = (confirmed_at IS NULL) AND (confirmed_at IS NULL) = "
            "(confirmed_ledger_no IS NULL)",
            name="ck_sales_shipment_confirmed_by_7",
        ),
        CheckConstraint(
            "(dispatched_by IS NULL) = (dispatched_at IS NULL) AND (dispatched_at IS NULL) = "
            "(dispatched_ledger_no IS NULL)",
            name="ck_sales_shipment_dispatched_by_8",
        ),
        CheckConstraint(
            "dispatched_at IS NULL OR confirmed_at IS NOT NULL",
            name="ck_sales_shipment_dispatched_at_9",
        ),
        CheckConstraint(
            "confirmed_at >= created_at AND dispatched_at >= confirmed_at",
            name="ck_sales_shipment_confirmed_at_10",
        ),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_sales_shipment_created_by"),
        ForeignKeyConstraint(
            ["created_ledger_no","created_by","created_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_sales_shipment_created_ledger_no_created_by_created_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["confirmed_ledger_no","confirmed_by","confirmed_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_sales_shipment_confirmed_ledger_no_confirmed_by_confirmed_at",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["dispatched_ledger_no","dispatched_by","dispatched_at"],
            ["operation_ledger.no","operation_ledger.actor_id","operation_ledger.operated_at"],
            name="fk_sales_shipment_dispatched_ledger_no_dispatched_by_d_1c1f8a10",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("idx_sales_shipment_order_no_created_at_no", "order_no", "created_at", "no"),
        Index(
            "idx_sales_shipment_confirmed_by_reference",
            "confirmed_by",
            postgresql_where=text("confirmed_by IS NOT NULL"),
        ),
        Index(
            "idx_sales_shipment_dispatched_by_reference",
            "dispatched_by",
            postgresql_where=text("dispatched_by IS NOT NULL"),
        ),
        Index("idx_sales_shipment_created_by_reference", "created_by"),
        Index("idx_sales_shipment_created_ledger_no_reference", "created_ledger_no"),
        Index(
            "idx_sales_shipment_confirmed_ledger_no_reference",
            "confirmed_ledger_no",
            postgresql_where=text("confirmed_ledger_no IS NOT NULL"),
        ),
        Index(
            "idx_sales_shipment_dispatched_ledger_no_reference",
            "dispatched_ledger_no",
            postgresql_where=text("dispatched_ledger_no IS NOT NULL"),
        ),
    )

    reversed_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    order_no: Mapped[str] = mapped_column(Text, nullable=False)
    customer_code: Mapped[str] = mapped_column(Text, nullable=False)
    sender_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    confirmed_ledger_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    dispatched_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    dispatched_ledger_no: Mapped[str | None] = mapped_column(Text, nullable=True)


class SalesShipmentItem(Base):
    __tablename__ = "sales_shipment_item"
    __table_args__ = (
        ForeignKeyConstraint(
            ["shipment_no","order_no"],
            ["sales_shipment.no","sales_shipment.order_no"],
            name="fk_sales_shipment_item_shipment_no_order_no",
        ),
        ForeignKeyConstraint(
            ["order_item_id","order_no"],
            ["customer_order_item.id","customer_order_item.order_no"],
            name="fk_sales_shipment_item_order_item_id_order_no",
        ),
        ForeignKeyConstraint(
            ["product_code","version","edition"],
            ["product_edition.product_code","product_edition.version","product_edition.edition"],
            name="fk_sales_shipment_item_product_code_version_edition",
        ),
        UniqueConstraint(
            "shipment_no",
            "order_item_id",
            "product_code",
            "version",
            "edition",
            name="uq_sales_shipment_item_shipment_no_order_item_id_produ_154b5485",
        ),
        Index("idx_sales_shipment_item_order_item_id_shipment_no", "order_item_id", "shipment_no"),
        Index("idx_sales_shipment_item_product_code_reference", "product_code"),
    )

    shipment_no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    order_item_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, nullable=False)
    order_no: Mapped[str] = mapped_column(Text, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    edition: Mapped[str] = mapped_column(Text, nullable=False)


class SalesShipmentLine(Base):
    __tablename__ = "sales_shipment_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ["shipment_no","order_item_id","product_code","version","edition"],
            [
                "sales_shipment_item.shipment_no",
                "sales_shipment_item.order_item_id",
                "sales_shipment_item.product_code",
                "sales_shipment_item.version",
                "sales_shipment_item.edition",
            ],
            name="fk_sales_shipment_line_shipment_no_order_item_id_produ_1d4f5e61",
        ),
        ForeignKeyConstraint(
            ["stock_in_warehouse_id"],
            ["stock_in_warehouse.id"],
            name="fk_sales_shipment_line_stock_in_warehouse_id",
        ),
        UniqueConstraint("shipment_no", "line_no", name="uq_sales_shipment_line_shipment_no_line_no"),
        UniqueConstraint(
            "shipment_no",
            "order_item_id",
            "stock_in_warehouse_id",
            name="uq_sales_shipment_line_shipment_no_order_item_id_stock_ab8ca7fb",
        ),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_sales_shipment_line_quantity_5"),
        CheckConstraint("line_no > 0", name="ck_sales_shipment_line_line_no_6"),
        Index("idx_sales_shipment_line_stock_in_warehouse_id", "stock_in_warehouse_id"),
        Index("idx_sales_shipment_line_order_item_id", "order_item_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    shipment_no: Mapped[str] = mapped_column(Text, nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    order_item_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    edition: Mapped[str] = mapped_column(Text, nullable=False)
    stock_in_warehouse_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)


class StockSourceBalance(Base):
    __tablename__ = "stock_source_balance"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_ledger_line_id"],
            ["operation_ledger_line.id"],
            name="fk_stock_source_balance_source_ledger_line_id",
        ),
        ForeignKeyConstraint(
            ["stock_in_operation_id"],
            ["stock_in_operation.id"],
            name="fk_stock_source_balance_stock_in_operation_id",
        ),
        ForeignKeyConstraint(
            ["stock_in_warehouse_id"],
            ["stock_in_warehouse.id"],
            name="fk_stock_source_balance_stock_in_warehouse_id",
        ),
        ForeignKeyConstraint(
            ["stock_in_transit_id"],
            ["stock_in_transit.id"],
            name="fk_stock_source_balance_stock_in_transit_id",
        ),
        CheckConstraint(
            "num_nonnulls(stock_in_operation_id, stock_in_warehouse_id, stock_in_transit_id) = 1",
            name="ck_stock_source_balance_num_nonnulls_5",
        ),
        CheckConstraint(
            "remaining_quantity BETWEEN 0 AND 9007199254740991",
            name="ck_stock_source_balance_remaining_quantity_6",
        ),
        CheckConstraint(
            "reserved_quantity BETWEEN 0 AND remaining_quantity",
            name="ck_stock_source_balance_reserved_quantity_7",
        ),
        Index(
            "idx_stock_source_balance_stock_in_operation_id_source__5af2a1b3",
            "stock_in_operation_id",
            "source_ledger_line_id",
            postgresql_where=text("stock_in_operation_id IS NOT NULL AND remaining_quantity > 0"),
        ),
        Index(
            "idx_stock_source_balance_stock_in_warehouse_id_source__6a0e2341",
            "stock_in_warehouse_id",
            "source_ledger_line_id",
            postgresql_where=text("stock_in_warehouse_id IS NOT NULL AND remaining_quantity > 0"),
        ),
        Index(
            "idx_stock_source_balance_stock_in_transit_id_source_le_7bdb0101",
            "stock_in_transit_id",
            "source_ledger_line_id",
            postgresql_where=text("stock_in_transit_id IS NOT NULL AND remaining_quantity > 0"),
        ),
        Index(
            "idx_stock_source_balance_stock_in_operation_id_reference",
            "stock_in_operation_id",
            postgresql_where=text("stock_in_operation_id IS NOT NULL"),
        ),
        Index(
            "idx_stock_source_balance_stock_in_warehouse_id_reference",
            "stock_in_warehouse_id",
            postgresql_where=text("stock_in_warehouse_id IS NOT NULL"),
        ),
        Index(
            "idx_stock_source_balance_stock_in_transit_id_reference",
            "stock_in_transit_id",
            postgresql_where=text("stock_in_transit_id IS NOT NULL"),
        ),
    )

    source_ledger_line_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, nullable=False)
    stock_in_operation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    stock_in_warehouse_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    stock_in_transit_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    remaining_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    reserved_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))


class PurchaseOrder(Base):
    __tablename__ = "purchase_order"
    __table_args__ = (
        ForeignKeyConstraint(["task_id"], ["operation_task.id"], name="purchase_order_task_id_fkey"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_purchase_order_quantity"),
        Index("idx_purchase_order_task", "task_id"),
    )
    no: Mapped[str] = mapped_column(Text, primary_key=True)
    task_id: Mapped[int] = mapped_column(BigInteger)
    quantity: Mapped[int] = mapped_column(BigInteger)


class PurchaseReceipt(Base):
    __tablename__ = "purchase_receipt"
    __table_args__ = (
        ForeignKeyConstraint(["ledger_no"], ["operation_ledger.no"], name="purchase_receipt_ledger_no_fkey", deferrable=True, initially="DEFERRED"),
        ForeignKeyConstraint(["purchase_no"], ["purchase_order.no"], name="purchase_receipt_purchase_no_fkey"),
        ForeignKeyConstraint(["warehouse_code"], ["warehouse_bin.code"], name="purchase_receipt_warehouse_code_fkey"),
        CheckConstraint("received BETWEEN 1 AND 9007199254740991 AND accepted >= 0 AND returned >= 0 "
                        "AND received = accepted + returned", name="ck_purchase_receipt_quantities"),
        CheckConstraint("length(note) <= 1000 AND (returned = 0 OR coalesce(btrim(note), '') <> '')",
                        name="ck_purchase_receipt_note"),
        Index("idx_purchase_receipt_order", "purchase_no"),
        Index("idx_purchase_receipt_bin", "warehouse_code"),
    )
    ledger_no: Mapped[str] = mapped_column(Text, primary_key=True)
    purchase_no: Mapped[str] = mapped_column(Text)
    warehouse_code: Mapped[str] = mapped_column(Text)
    received: Mapped[int] = mapped_column(BigInteger)
    accepted: Mapped[int] = mapped_column(BigInteger)
    returned: Mapped[int] = mapped_column(BigInteger)
    note: Mapped[str | None] = mapped_column(Text)
