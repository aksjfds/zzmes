"""Target ORM for the new database; no engine or legacy mappings."""

from datetime import datetime
from uuid import UUID as UUIDValue

from schema_base import Base
from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    CheckConstraint,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Sequence,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column


class OperationLedger(Base):
    __tablename__ = "operation_ledger"
    __table_args__ = (
        CheckConstraint("receipt_note IS NULL OR (action_kind IN ('inspection_receive', 'qc_direct_transfer_receive', 'material_move_receive', 'manual_stock') AND length(btrim(receipt_note)) BETWEEN 1 AND 1000)", name="ck_operation_ledger_receipt_note"),
        CheckConstraint("btrim(no) <> ''", name="ck_operation_ledger_btrim_1"),
        ForeignKeyConstraint(["actor_id"], ["users.id"], name="fk_operation_ledger_actor_id"),
        ForeignKeyConstraint(
            ["department_code"],
            ["department.code"],
            name="fk_operation_ledger_department_code",
        ),
        UniqueConstraint("actor_id", "request_id", name="uq_operation_ledger_actor_id_request_id"),
        CheckConstraint("request_digest ~ '^[0-9a-f]{64}$'", name="ck_operation_ledger_request_digest_5"),
        CheckConstraint("jsonb_typeof(result_payload) = 'object'", name="ck_operation_ledger_jsonb_typeof_6"),
        UniqueConstraint("no", "actor_id", "operated_at", name="uq_operation_ledger_no_actor_id_operated_at"),
        Index(
            "idx_operation_ledger_department_code_operated_at_desc_no_desc",
            "department_code",
            text("operated_at DESC"),
            text("no DESC"),
        ),
        Index(
            "idx_operation_ledger_operated_at_desc_no_desc",
            text("operated_at DESC"),
            text("no DESC"),
        ),
        Index(
            "idx_operation_ledger_record_kind_record_no_operated_at_no",
            "record_kind",
            "record_no",
            "operated_at",
            "no",
        ),
    )

    receipt_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    action_kind: Mapped[str] = mapped_column(Text, nullable=False)
    record_kind: Mapped[str] = mapped_column(Text, nullable=False)
    record_no: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    department_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    operated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("clock_timestamp()"))
    request_id: Mapped[UUIDValue] = mapped_column(UUID(as_uuid=True), nullable=False)
    request_digest: Mapped[str] = mapped_column(Text, nullable=False)
    result_payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)


class OperationLedgerLine(Base):
    __tablename__ = "operation_ledger_line"
    __table_args__ = (
        CheckConstraint("receipt_lost_quantity = 0 OR (reservation_id IS NOT NULL AND receipt_lost_quantity BETWEEN 1 AND -reserved_quantity_delta)", name="ck_operation_ledger_line_receipt_lost_quantity"),
        ForeignKeyConstraint(
            ["ledger_no"],
            ["operation_ledger.no"],
            name="fk_operation_ledger_line_ledger_no",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["stock_in_operation_id"],
            ["stock_in_operation.id"],
            name="fk_operation_ledger_line_stock_in_operation_id",
        ),
        ForeignKeyConstraint(
            ["stock_in_warehouse_id"],
            ["stock_in_warehouse.id"],
            name="fk_operation_ledger_line_stock_in_warehouse_id",
        ),
        ForeignKeyConstraint(
            ["stock_in_transit_id"],
            ["stock_in_transit.id"],
            name="fk_operation_ledger_line_stock_in_transit_id",
        ),
        ForeignKeyConstraint(
            ["reservation_id"],
            ["stock_reservation.id"],
            name="fk_operation_ledger_line_reservation_id",
        ),
        ForeignKeyConstraint(
            ["order_item_id"],
            ["customer_order_item.id"],
            name="fk_operation_ledger_line_order_item_id",
        ),
        UniqueConstraint("ledger_no", "line_no", name="uq_operation_ledger_line_ledger_no_line_no"),
        CheckConstraint("line_no > 0", name="ck_operation_ledger_line_line_no_8"),
        CheckConstraint(
            "quantity_delta BETWEEN -9007199254740991 AND 9007199254740991",
            name="ck_operation_ledger_line_quantity_delta_9",
        ),
        CheckConstraint(
            "reserved_quantity_delta BETWEEN -9007199254740991 AND 9007199254740991",
            name="ck_operation_ledger_line_reserved_quantity_delta_10",
        ),
        CheckConstraint(
            "delivered_quantity_delta BETWEEN -9007199254740991 AND 9007199254740991",
            name="ck_operation_ledger_line_delivered_quantity_delta_11",
        ),
        CheckConstraint(
            "(quantity_delta <> 0 AND reserved_quantity_delta = 0 AND delivered_quantity_delta = 0 "
            "AND num_nonnulls(stock_in_operation_id, stock_in_warehouse_id, stock_in_transit_id) = "
            "1 AND reservation_id IS NULL AND order_item_id IS NULL) OR (quantity_delta = 0 AND "
            "reserved_quantity_delta <> 0 AND delivered_quantity_delta = 0 AND "
            "num_nonnulls(stock_in_operation_id, stock_in_warehouse_id, stock_in_transit_id) = 1 "
            "AND reservation_id IS NOT NULL AND order_item_id IS NULL) OR (quantity_delta = 0 AND "
            "reserved_quantity_delta = 0 AND delivered_quantity_delta <> 0 AND "
            "num_nonnulls(stock_in_operation_id, stock_in_warehouse_id, stock_in_transit_id, "
            "reservation_id) = 0 AND order_item_id IS NOT NULL)",
            name="ck_operation_ledger_line_quantity_delta_12",
        ),
        Index(
            "idx_operation_ledger_line_stock_in_operation_id_id_active",
            "stock_in_operation_id",
            "id",
            postgresql_where=text("stock_in_operation_id IS NOT NULL"),
        ),
        Index(
            "idx_operation_ledger_line_stock_in_warehouse_id_id_active",
            "stock_in_warehouse_id",
            "id",
            postgresql_where=text("stock_in_warehouse_id IS NOT NULL"),
        ),
        Index(
            "idx_operation_ledger_line_stock_in_transit_id_id_active",
            "stock_in_transit_id",
            "id",
            postgresql_where=text("stock_in_transit_id IS NOT NULL"),
        ),
        Index(
            "idx_operation_ledger_line_reservation_id_id_active",
            "reservation_id",
            "id",
            postgresql_where=text("reservation_id IS NOT NULL"),
        ),
        Index(
            "idx_operation_ledger_line_order_item_id_id_active",
            "order_item_id",
            "id",
            postgresql_where=text("order_item_id IS NOT NULL"),
        ),
    )

    receipt_lost_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_in_operation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    stock_in_warehouse_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    stock_in_transit_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reservation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    order_item_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quantity_delta: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    reserved_quantity_delta: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    delivered_quantity_delta: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))


class MaterialStockConsumption(Base):
    __tablename__ = "material_stock_consumption"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_ledger_line_id"],
            ["operation_ledger_line.id"],
            name="fk_material_stock_consumption_source_ledger_line_id",
        ),
        ForeignKeyConstraint(
            ["consumer_ledger_line_id"],
            ["operation_ledger_line.id"],
            name="fk_material_stock_consumption_consumer_ledger_line_id",
        ),
        ForeignKeyConstraint(
            ["output_ledger_line_id"],
            ["operation_ledger_line.id"],
            name="fk_material_stock_consumption_output_ledger_line_id",
        ),
        UniqueConstraint(
            "source_ledger_line_id",
            "consumer_ledger_line_id",
            "output_ledger_line_id",
            name="uq_material_stock_consumption_source_ledger_line_id_co_d21cc99e",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "quantity BETWEEN 1 AND 9007199254740991",
            name="ck_material_stock_consumption_quantity_5",
        ),
        CheckConstraint(
            "source_ledger_line_id <> consumer_ledger_line_id",
            name="ck_material_stock_consumption_source_ledger_line_id_6",
        ),
        CheckConstraint(
            "output_ledger_line_id IS NULL OR (output_ledger_line_id <> source_ledger_line_id AND "
            "output_ledger_line_id <> consumer_ledger_line_id)",
            name="ck_material_stock_consumption_output_ledger_line_id_7",
        ),
        Index("idx_material_stock_consumption_consumer_ledger_line_id_id", "consumer_ledger_line_id", "id"),
        Index(
            "idx_material_stock_consumption_output_ledger_line_id_id_active",
            "output_ledger_line_id",
            "id",
            postgresql_where=text("output_ledger_line_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    source_ledger_line_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    consumer_ledger_line_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    output_ledger_line_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)


operation_ledger_no_sequence = Sequence(
    "operation_ledger_no_seq", metadata=Base.metadata, data_type=BigInteger(),
)


class OperationReversal(Base):
    __tablename__ = "operation_reversal"
    __table_args__ = (
        ForeignKeyConstraint(["original_ledger_no"], ["operation_ledger.no"], name="fk_operation_reversal_original"),
        ForeignKeyConstraint(
            ["reversal_ledger_no", "operator_id", "reversed_at"],
            ["operation_ledger.no", "operation_ledger.actor_id", "operation_ledger.operated_at"],
            name="fk_operation_reversal_ledger", deferrable=True, initially="DEFERRED",
        ),
        UniqueConstraint("reversal_ledger_no", name="uq_operation_reversal_ledger"),
        CheckConstraint("original_ledger_no <> reversal_ledger_no", name="ck_operation_reversal_different"),
        CheckConstraint("length(btrim(reason)) BETWEEN 1 AND 500", name="ck_operation_reversal_reason"),
    )

    original_ledger_no: Mapped[str] = mapped_column(Text, primary_key=True)
    reversal_ledger_no: Mapped[str] = mapped_column(Text, nullable=False)
    operator_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reversed_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
