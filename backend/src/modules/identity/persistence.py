"""Target ORM for the new database; no engine or legacy mappings."""

from datetime import datetime

from schema_base import Base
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


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username", name="uq_users_username"),
        UniqueConstraint("id", "department_code", name="uq_users_id_department_code"),
        ForeignKeyConstraint(["department_code"], ["department.code"], name="fk_users_department_code"),
        CheckConstraint(
            "role IN ('production', 'engineer', 'business', 'planner', 'system_admin')",
            name="ck_users_role_5",
        ),
        CheckConstraint("(role = 'production') = (department_code IS NOT NULL)", name="ck_users_role_6"),
        CheckConstraint("(role = 'system_admin') = is_system", name="ck_users_role_7"),
        CheckConstraint(
            "(is_system AND position = 'administrator') OR (NOT is_system AND (position IN "
            "('supervisor', 'clerk') OR (position = 'archived' AND deleted_at IS NOT NULL "
            "AND NOT enabled AND password_hash IS NULL AND permissions IS NULL)))",
            name="ck_users_is_system_8",
        ),
        CheckConstraint(
            "(deleted_at IS NULL OR NOT enabled) AND (NOT is_system OR enabled)",
            name="ck_users_deleted_at_11",
        ),
        CheckConstraint("revision >= 1", name="ck_users_revision_12"),
        ForeignKeyConstraint(["clerk_group_code", "department_code"], ["group.code", "group.department_code"],
                             name="fk_users_clerk_group"),
        ForeignKeyConstraint(["clerk_workshop_code", "department_code"], ["workshop.code", "workshop.department_code"],
                             name="fk_users_clerk_workshop"),
        CheckConstraint(
            "(clerk_scope IS NOT NULL) = (role = 'production' AND (position = 'clerk' OR (position = 'supervisor' AND department_code = 'polishing')) AND deleted_at IS NULL) "
            "AND (position <> 'supervisor' OR clerk_scope IS NULL OR clerk_scope IN ('group', 'workshop')) "
            "AND (clerk_scope IS NULL OR clerk_scope IN ('department', 'group', 'workshop')) "
            "AND (clerk_group_code IS NOT NULL) = (clerk_scope IS NOT DISTINCT FROM 'group') "
            "AND (clerk_workshop_code IS NOT NULL) = (clerk_scope IS NOT DISTINCT FROM 'workshop')",
            name="ck_users_clerk_scope",
        ),
        Index("idx_users_clerk_group", "clerk_group_code", "department_code"),
        Index("idx_users_clerk_workshop", "clerk_workshop_code", "department_code"),
        Index("idx_users_department_code", "department_code"),
        Index(
            "uq_users_coalesce_department_code_role_active",
            text("(COALESCE(department_code, role))"),
            text("(COALESCE(clerk_scope, 'department'))"),
            text("(COALESCE(clerk_group_code, clerk_workshop_code, ''))"),
            unique=True,
            postgresql_where=text("enabled AND position = 'supervisor'"),
        ),
        Index("uq_users_role_active", "role", unique=True, postgresql_where=text("is_system")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    username: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("FALSE"))
    role: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    deleted_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    department_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    permissions: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    clerk_scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    clerk_group_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    clerk_workshop_code: Mapped[str | None] = mapped_column(Text, nullable=True)


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_sessions_user_id", ondelete="CASCADE"),
        UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
        CheckConstraint("idle_expires_at <= expires_at", name="ck_user_sessions_idle_expires_at_3"),
        Index("idx_user_sessions_user_id", "user_id"),
        Index("idx_user_sessions_idle_expires_at", "idle_expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True, nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    csrf_token: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    idle_expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
