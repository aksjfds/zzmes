"""Target ORM for the new database; no engine or legacy mappings."""

from datetime import date, datetime

from core.schema_base import Base
from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column


class CustomerOrder(Base):
    __tablename__ = "customer_order"
    __table_args__ = (
        CheckConstraint("btrim(no) <> ''", name="ck_customer_order_btrim_1"),
        ForeignKeyConstraint(["customer_code"], ["customer.code"], name="fk_customer_order_customer_code"),
        ForeignKeyConstraint(["closed_by"], ["users.id"], name="fk_customer_order_closed_by"),
        UniqueConstraint("no", "customer_code", name="uq_customer_order_no_customer_code"),
        CheckConstraint("delivery_date >= order_date", name="ck_customer_order_delivery_date_5"),
        CheckConstraint("(closed_by IS NULL) = (closed_at IS NULL)", name="ck_customer_order_closed_by_6"),
        CheckConstraint("closed_at >= created_at", name="ck_customer_order_closed_at_7"),
        CheckConstraint("revision > 0", name="ck_customer_order_revision_8"),
        CheckConstraint("status IN ('draft', 'published', 'cancelled', 'completed', 'closed')",
                        name="ck_customer_order_status"),
        CheckConstraint("(status = 'closed') = (closed_at IS NOT NULL)", name="ck_customer_order_closed_status"),
        ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_customer_order_created_by"),
        Index("idx_customer_order_customer_code_order_date_no", "customer_code", "order_date", "no"),
        Index("idx_customer_order_delivery_date_no", "delivery_date", "no"),
        Index(
            "idx_customer_order_closed_by_reference",
            "closed_by",
            postgresql_where=text("closed_by IS NOT NULL"),
        ),
        Index("idx_customer_order_created_by_reference", "created_by"),
    )

    no: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    customer_code: Mapped[str] = mapped_column(Text, nullable=False)
    upstream_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    created_by: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    closed_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))


class CustomerOrderItem(Base):
    __tablename__ = "customer_order_item"
    __table_args__ = (
        ForeignKeyConstraint(["order_no"], ["customer_order.no"], name="fk_customer_order_item_order_no"),
        UniqueConstraint("id", "order_no", name="uq_customer_order_item_id_order_no"),
        CheckConstraint("quantity BETWEEN 1 AND 9007199254740991", name="ck_customer_order_item_quantity_3"),
        CheckConstraint(
            "delivered_quantity BETWEEN 0 AND quantity",
            name="ck_customer_order_item_delivered_quantity_4",
        ),
        CheckConstraint("btrim(customer_product_code) <> ''", name="ck_customer_order_item_btrim_5"),
        Index("idx_customer_order_item_order_no_id", "order_no", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    order_no: Mapped[str] = mapped_column(Text, nullable=False)
    customer_product_code: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    delivered_quantity: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
