from datetime import datetime

from sqlalchemy import BigInteger, Text, column, delete, func, select, table, update
from sqlalchemy.orm import Session

from modules.identity.persistence import User, UserSession

# 数据库视图由工序归属实时展开，不能作为授权表写入。
workshops = table("user_workshop", column("user_id", BigInteger), column("workshop_code", Text))
nodes = table("user_operation_node", column("user_id", BigInteger), column("operation_node_code", Text))


def workshop_codes_projection():
    return select(func.array_agg(workshops.c.workshop_code)).where(
        workshops.c.user_id == User.id).correlate(User).scalar_subquery()


def operation_codes_projection():
    return select(func.array_agg(nodes.c.operation_node_code)).where(
        nodes.c.user_id == User.id).correlate(User).scalar_subquery()


def account_operation_codes(session: Session, user: User) -> list[str]:
    if user.position != 'clerk' or user.department_code is None:
        return []
    return list(session.scalars(select(nodes.c.operation_node_code).where(nodes.c.user_id == user.id)))


def account_workshop_codes(session: Session, user: User) -> list[str]:
    if user.position != 'clerk' or user.department_code is None:
        return []
    return list(session.scalars(select(workshops.c.workshop_code).where(workshops.c.user_id == user.id)))


def find_user_for_login(session: Session, username: str) -> User | None:
    return (
        session.query(User)
        .filter(User.username == username, User.enabled.is_(True), User.deleted_at.is_(None))
        .with_for_update()
        .one_or_none()
    )


def delete_user_sessions(session: Session, user_id: int) -> None:
    session.query(UserSession).filter(UserSession.user_id == user_id).delete()


def delete_expired_sessions(session: Session, now: datetime) -> None:
    session.query(UserSession).filter(UserSession.idle_expires_at <= now).delete()


def delete_session(session: Session, session_id: int) -> None:
    session.execute(delete(UserSession).where(UserSession.id == session_id))


def find_session_user(session: Session, token_hash: str) -> tuple[UserSession, User, list[str] | None, list[str] | None] | None:
    return (
        session.query(UserSession, User, workshop_codes_projection(), operation_codes_projection())
        .join(User, User.id == UserSession.user_id)
        .filter(UserSession.token_hash == token_hash)
        .one_or_none()
    )


def extend_session_idle_deadline(
    session: Session, session_id: int, *, now: datetime, deadline: datetime, renewal_cutoff: datetime,
) -> None:
    session.execute(
        update(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.idle_expires_at > now,
            UserSession.idle_expires_at <= renewal_cutoff,
        )
        .values(idle_expires_at=deadline)
        .execution_options(synchronize_session=False)
    )
