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
from sqlalchemy.dialects.postgresql import JSONB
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
            "AND NOT enabled AND password_hash IS NULL)))",
            name="ck_users_is_system_8",
        ),
        CheckConstraint(
            "(deleted_at IS NULL OR NOT enabled) AND (NOT is_system OR enabled)",
            name="ck_users_deleted_at_11",
        ),
        CheckConstraint("revision >= 1", name="ck_users_revision_12"),
        Index("idx_users_department_code", "department_code"),
        Index(
            "uq_users_coalesce_department_code_role_active",
            text("(COALESCE(department_code, role))"),
            unique=True,
            postgresql_where=text("enabled AND position = 'supervisor' AND department_code IS DISTINCT FROM 'polishing'"),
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
    uses_default_permissions: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("TRUE"))
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class Permission(Base):
    __tablename__ = "permission"

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str] = mapped_column(Text)
    group_name: Mapped[str] = mapped_column(Text)


class DepartmentPermission(Base):
    __tablename__ = "department_permission"
    __table_args__ = (
        ForeignKeyConstraint(["permission_code"], ["permission.code"], name="fk_department_permission_code"),
        Index("idx_department_permission_code", "permission_code"),
    )

    department_code: Mapped[str] = mapped_column(Text, primary_key=True)
    permission_code: Mapped[str] = mapped_column(Text, primary_key=True)
    supervisor_default: Mapped[bool] = mapped_column(Boolean)
    clerk_default: Mapped[bool] = mapped_column(Boolean)
    label: Mapped[str] = mapped_column(Text)
    group_name: Mapped[str] = mapped_column(Text)


class UserPermission(Base):
    __tablename__ = "user_permission"
    __table_args__ = (
        ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_permission_user"),
        ForeignKeyConstraint(["permission_code"], ["permission.code"], name="fk_user_permission_code"),
        Index("idx_user_permission_code", "permission_code"),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    permission_code: Mapped[str] = mapped_column(Text, primary_key=True)


class UserScope(Base):
    __tablename__ = "user_scope"
    __table_args__ = (
        ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_scope_user"),
        CheckConstraint("scope_type IN ('department', 'operation', 'workshop', 'warehouse')", name="ck_user_scope_type"),
        CheckConstraint("btrim(scope_code) <> ''", name="ck_user_scope_code"),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    scope_type: Mapped[str] = mapped_column(Text, primary_key=True)
    scope_code: Mapped[str] = mapped_column(Text, primary_key=True)


class PermissionLog(Base):
    __tablename__ = "permission_log"
    __table_args__ = (
        ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_permission_log_user"),
        ForeignKeyConstraint(["operator_id"], ["users.id"], name="fk_permission_log_operator"),
        Index("idx_permission_log_user", "user_id", "id"),
        Index("idx_permission_log_operator", "operator_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    operator_id: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    before_state: Mapped[dict] = mapped_column(JSONB)
    after_state: Mapped[dict] = mapped_column(JSONB)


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
