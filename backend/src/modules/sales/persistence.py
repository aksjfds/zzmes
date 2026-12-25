"""Target ORM for the new database; no engine or legacy mappings."""

from core.schema_base import Base
from sqlalchemy import (
    CheckConstraint,
    Index,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column


class Customer(Base):
    __tablename__ = "customer"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_customer_btrim_1"),
        CheckConstraint("btrim(name) <> ''", name="ck_customer_btrim_2"),
        Index("idx_customer_name_code", "name", "code"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
