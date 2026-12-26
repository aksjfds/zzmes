"""Target ORM for the new database; no engine or legacy mappings."""

from datetime import datetime

from core.schema_base import Base
from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column


class ProductionPlan(Base):
    __tablename__ = "production_plan"
    __table_args__ = (
        CheckConstraint("btrim(no) <> ''", name="ck_production_plan_btrim_1"),
        CheckConstraint(
            "status IN ('draft', 'published', 'completed', 'cancelled')",
            name="ck_production_plan_status_2",
        ),
        CheckConstraint("revision > 0", name="ck_production_plan_revision_3"),
        ForeignKeyConstraint(["published_by"], ["users.id"], name="fk_production_plan_published_by"),
        ForeignKeyConstraint(["completed_by"], ["users.id"], name="fk_production_plan_completed_by"),
        ForeignKeyConstraint(["cancelled_by"], ["users.id"], name="fk_production_plan_cancelled_by"),
        CheckConstraint(
            "(published_by IS NOT NULL) = (status IN ('published', 'completed'))",
            name="ck_production_plan_published_by_7",
        ),
        CheckConstraint(
            "(published_at IS NOT NULL) = (published_by IS NOT NULL)",
            name="ck_production_plan_published_at_8",
        ),
        CheckConstraint(
            "(completed_by IS NOT NULL) = (status = 'completed')",
            name="ck_production_plan_completed_by_9",
        ),
        CheckConstraint(
            "(completed_at IS NOT NULL) = (completed_by IS NOT NULL)",
            name="ck_production_plan_completed_at_10",
        ),
        CheckConstraint(
            "(cancelled_by IS NOT NULL) = (status = 'cancelled')",
            name="ck_production_plan_cancelled_by_11",
        ),
        CheckConstraint(
            "(cancelled_at IS NOT NULL) = (cancelled_by IS NOT NULL)",
            name="ck_production_plan_cancelled_at_12",
        ),
        CheckConstraint(
            "published_at >= created_at AND completed_at >= published_at AND cancelled_at >= created_at",
            name="ck_production_plan_published_at_13",
        ),
        ForeignKeyConstraint(["order_no"], ["customer_order.no"], name="fk_production_plan_order_no"),
        ForeignKeyConstraint(
            ["source_plan_no", "order_no"], ["production_plan.no", "production_plan.order_no"],
            name="fk_production_plan_source",
        ),
        CheckConstraint("source_plan_no <> no", name="ck_production_plan_source"),
        Index("idx_production_plan_source", "source_plan_no", "order_no", postgresql_where=text("source_plan_no IS NOT NULL")),
        UniqueConstraint("no", "order_no", name="uq_production_plan_no_order_no"),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_production_plan_created_by"),
        Index("idx_production_plan_order_no_created_at_no", "order_no", "created_at", "no"),
        Index("idx_production_plan_status_created_at_no", "status", "created_at", "no"),
        Index(
            "idx_production_plan_published_by_reference",
            "published_by",
            postgresql_where=text("published_by IS NOT NULL"),
        ),
        Index(
            "idx_production_plan_completed_by_reference",
            "completed_by",
            postgresql_where=text("completed_by IS NOT NULL"),
        ),
        Index(
            "idx_production_plan_cancelled_by_reference",
            "cancelled_by",
            postgresql_where=text("cancelled_by IS NOT NULL"),
        ),
        Index("idx_production_plan_created_by_reference", "created_by"),
    )

    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    published_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    completed_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    cancelled_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    order_no: Mapped[str] = mapped_column(Text, nullable=False)
    source_plan_no: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProductionPlanItem(Base):
    __tablename__ = "production_plan_item"
    __table_args__ = (
        ForeignKeyConstraint(["source_plan_item_id"], ["production_plan_item.id"], name="fk_production_plan_item_source"),
        UniqueConstraint("source_plan_item_id", "plan_no", name="uq_production_plan_item_source"),
        ForeignKeyConstraint(
            ["plan_no","order_no"],
            ["production_plan.no","production_plan.order_no"],
            name="fk_production_plan_item_plan_no_order_no",
        ),
        ForeignKeyConstraint(
            ["order_item_id","order_no"],
            ["customer_order_item.id","customer_order_item.order_no"],
            name="fk_production_plan_item_order_item_id_order_no",
        ),
        ForeignKeyConstraint(
            ["product_code","finishing_code","version"],
            ["product_version.product_code","product_version.finishing_code","product_version.version"],
            name="fk_production_plan_item_product_code_finishing_code_version",
        ),
        UniqueConstraint(
            "id",
            "product_code",
            "finishing_code",
            "version",
            name="uq_production_plan_item_id_product_code_finishing_code_version",
        ),
        UniqueConstraint(
            "plan_no",
            "order_item_id",
            "product_code",
            "finishing_code",
            "version",
            name="uq_production_plan_item_plan_no_order_item_id_product__c0c73bcc",
        ),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_production_plan_item_quantity_6"),
        Index("idx_production_plan_item_order_item_id_order_no", "order_item_id", "order_no"),
        Index("idx_production_plan_item_product_code_finishing_code_version", "product_code", "finishing_code", "version"),
        Index("idx_production_plan_item_plan_no_id", "plan_no", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    plan_no: Mapped[str] = mapped_column(Text, nullable=False)
    order_no: Mapped[str] = mapped_column(Text, nullable=False)
    order_item_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    frozen: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    source_plan_item_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class StockingPlan(Base):
    __tablename__ = "stocking_plan"
    __table_args__ = (
        CheckConstraint("btrim(no) <> ''", name="ck_stocking_plan_btrim_1"),
        CheckConstraint(
            "status IN ('draft', 'published', 'completed', 'cancelled')",
            name="ck_stocking_plan_status_2",
        ),
        CheckConstraint("revision > 0", name="ck_stocking_plan_revision_3"),
        ForeignKeyConstraint(["published_by"], ["users.id"], name="fk_stocking_plan_published_by"),
        ForeignKeyConstraint(["completed_by"], ["users.id"], name="fk_stocking_plan_completed_by"),
        ForeignKeyConstraint(["cancelled_by"], ["users.id"], name="fk_stocking_plan_cancelled_by"),
        CheckConstraint(
            "(published_by IS NOT NULL) = (status IN ('published', 'completed'))",
            name="ck_stocking_plan_published_by_7",
        ),
        CheckConstraint(
            "(published_at IS NOT NULL) = (published_by IS NOT NULL)",
            name="ck_stocking_plan_published_at_8",
        ),
        CheckConstraint(
            "(completed_by IS NOT NULL) = (status = 'completed')",
            name="ck_stocking_plan_completed_by_9",
        ),
        CheckConstraint(
            "(completed_at IS NOT NULL) = (completed_by IS NOT NULL)",
            name="ck_stocking_plan_completed_at_10",
        ),
        CheckConstraint(
            "(cancelled_by IS NOT NULL) = (status = 'cancelled')",
            name="ck_stocking_plan_cancelled_by_11",
        ),
        CheckConstraint(
            "(cancelled_at IS NOT NULL) = (cancelled_by IS NOT NULL)",
            name="ck_stocking_plan_cancelled_at_12",
        ),
        CheckConstraint(
            "published_at >= created_at AND completed_at >= published_at AND cancelled_at >= created_at",
            name="ck_stocking_plan_published_at_13",
        ),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_stocking_plan_created_by"),
        Index("idx_stocking_plan_status_created_at_no", "status", "created_at", "no"),
        Index(
            "idx_stocking_plan_published_by_reference",
            "published_by",
            postgresql_where=text("published_by IS NOT NULL"),
        ),
        Index(
            "idx_stocking_plan_completed_by_reference",
            "completed_by",
            postgresql_where=text("completed_by IS NOT NULL"),
        ),
        Index(
            "idx_stocking_plan_cancelled_by_reference",
            "cancelled_by",
            postgresql_where=text("cancelled_by IS NOT NULL"),
        ),
        Index("idx_stocking_plan_created_by_reference", "created_by"),
    )

    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    published_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    completed_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    cancelled_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)


class StockingPlanItem(Base):
    __tablename__ = "stocking_plan_item"
    __table_args__ = (
        ForeignKeyConstraint(["plan_no"], ["stocking_plan.no"], name="fk_stocking_plan_item_plan_no"),
        ForeignKeyConstraint(
            ["product_code","finishing_code","version"],
            ["product_version.product_code","product_version.finishing_code","product_version.version"],
            name="fk_stocking_plan_item_product_code_finishing_code_version",
        ),
        ForeignKeyConstraint(
            ["route_id","product_code","finishing_code","version"],
            ["product_route.id","product_route.product_code","product_route.finishing_code","product_route.version"],
            name="fk_stocking_plan_item_route_id_product_finishing_version",
        ),
        ForeignKeyConstraint(
            ["product_code","finishing_code","part_code"],
            ["product_part_bom.product_code","product_part_bom.finishing_code","product_part_bom.part_code"],
            name="fk_stocking_plan_item_product_code_finishing_code_part_code",
        ),
        ForeignKeyConstraint(
            ["route_id","first_node_code"],
            ["product_route_node.route_id","product_route_node.code"],
            name="fk_stocking_plan_item_route_id_first_node_code",
        ),
        ForeignKeyConstraint(
            ["route_id","entry_node_code"],
            ["product_route_node.route_id","product_route_node.code"],
            name="fk_stocking_plan_item_route_id_entry_node_code",
        ),
        ForeignKeyConstraint(
            ["qc_node_code"],
            ["product_operation_node.code"],
            name="fk_stocking_plan_item_qc_node_code",
        ),
        UniqueConstraint(
            "id",
            "product_code",
            "finishing_code",
            "version",
            name="uq_stocking_plan_item_id_product_code_finishing_code_version",
        ),
        UniqueConstraint(
            "plan_no",
            "product_code",
            "finishing_code",
            "version",
            "part_code",
            name="uq_stocking_plan_item_plan_product_finishing_version_part",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_stocking_plan_item_quantity_10"),
        CheckConstraint(
            "(item_kind = 'finished' AND num_nonnulls(part_code, first_node_code, "
            "entry_point_code, entry_node_code, qc_node_code) = 0) OR (item_kind = 'part' AND "
            "part_code IS NOT NULL AND first_node_code IS NOT NULL AND entry_point_code IS NOT "
            "NULL AND ((entry_node_code IS NOT NULL AND qc_node_code IS NULL) OR (entry_node_code "
            "IS NULL AND qc_node_code IS NOT NULL)))",
            name="ck_stocking_plan_item_item_kind_11",
        ),
        Index("idx_stocking_plan_item_product_code_finishing_code_version", "product_code", "finishing_code", "version"),
        Index("idx_stocking_plan_item_route_id_first_node_code", "route_id", "first_node_code"),
        Index("idx_stocking_plan_item_route_id_entry_node_code", "route_id", "entry_node_code"),
        Index(
            "idx_stocking_plan_item_qc_node_code_active",
            "qc_node_code",
            postgresql_where=text("qc_node_code IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    plan_no: Mapped[str] = mapped_column(Text, nullable=False)
    product_code: Mapped[str] = mapped_column(Text, nullable=False)
    finishing_code: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    item_kind: Mapped[str] = mapped_column(Text, nullable=False)
    part_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    route_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    first_node_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_point_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_node_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    qc_node_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
