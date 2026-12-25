"""Target ORM for the new database; no engine or legacy mappings."""

from core.schema_base import Base
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column


class Department(Base):
    __tablename__ = "department"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_department_btrim_1"),
        UniqueConstraint("name", name="uq_department_name"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)


class Group(Base):
    __tablename__ = "group"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_group_btrim_1"),
        ForeignKeyConstraint(["department_code"], ["department.code"], name="fk_group_department_code"),
        UniqueConstraint("code", "department_code", name="uq_group_code_department_code"),
        UniqueConstraint("department_code", "name", name="uq_group_department_code_name"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)


class Workshop(Base):
    __tablename__ = "workshop"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_workshop_btrim_1"),
        ForeignKeyConstraint(["department_code"], ["department.code"], name="fk_workshop_department_code"),
        ForeignKeyConstraint(
            ["group_code","department_code"],
            ["group.code","group.department_code"],
            name="fk_workshop_group_code_department_code",
        ),
        UniqueConstraint("code", "department_code", name="uq_workshop_code_department_code"),
        UniqueConstraint("department_code", "name", name="uq_workshop_department_code_name"),
        Index("idx_workshop_group_code_department_code", "group_code", "department_code"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)
    group_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))


class Worker(Base):
    __tablename__ = "worker"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_worker_btrim_1"),
        ForeignKeyConstraint(["workshop_code", "department_code"], ["workshop.code", "workshop.department_code"],
                             name="fk_worker_workshop_department"),
        Index("idx_worker_department_code_code", "department_code", "code"),
        ForeignKeyConstraint(["department_code"], ["department.code"], name="fk_worker_department_code"),
        CheckConstraint("(department_code = 'outsource') = (workshop_code IS NULL)", name="ck_worker_placement"),
        UniqueConstraint("code", "workshop_code", name="uq_worker_code_workshop_code"),
        CheckConstraint("pay_type IN ('piece', 'time')", name="ck_worker_pay_type_4"),
        Index("idx_worker_workshop_code_code", "workshop_code", "code"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)
    workshop_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    pay_type: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))


class Process(Base):
    group_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    __tablename__ = "process"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_process_btrim_1"),
        ForeignKeyConstraint(
            ["workshop_code","department_code"],
            ["workshop.code","workshop.department_code"],
            name="fk_process_workshop_code_department_code",
        ),
        ForeignKeyConstraint(["department_code"], ["department.code"], name="fk_process_department_code"),
        CheckConstraint("(department_code = 'outsource' AND workshop_code IS NULL AND group_code IS NULL) OR (department_code <> 'outsource' AND num_nonnulls(workshop_code, group_code) = 1)", name="ck_process_placement"),
        ForeignKeyConstraint(["group_code", "department_code"], ["group.code", "group.department_code"],
                             name="fk_process_group_department"),
        Index("idx_process_group_department", "group_code", "department_code"),
        UniqueConstraint("code", "workshop_code", name="uq_process_code_workshop_code"),
        Index("idx_process_workshop_code_code", "workshop_code", "code"),
        Index("idx_process_department_code_code", "department_code", "code"),
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str] = mapped_column(Text, nullable=False)
    workshop_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
