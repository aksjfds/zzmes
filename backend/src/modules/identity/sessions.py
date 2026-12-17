import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from config import get_settings
from domain.permissions import WORKSHOP_CATALOG_VIEW
from domain.time import utc_now

from database import SessionLocal
from modules.identity.authentication import authenticate_user, serialize_user
from modules.identity.permissions import CATALOG_DEPARTMENTS
from modules.identity.persistence import UserSession
from modules.identity.repository import (
    account_operation_codes,
    account_workshop_codes,
    delete_expired_sessions,
    delete_session,
    extend_session_idle_deadline,
    find_session_user,
)


class InvalidSession(Exception):
    pass


class ExpiredSession(InvalidSession):
    pass


@dataclass(frozen=True)
class AuthenticatedSession:
    session_id: int
    profile: dict
    csrf_token: str = field(repr=False)
    expires_at: datetime
    idle_expires_at: datetime


settings = get_settings()
idle_timeout = timedelta(minutes=settings.session_idle_timeout_minutes)
renewal_interval = min(timedelta(minutes=1), idle_timeout / 4)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _session_profile(user, workshop_codes, operation_node_codes):
    profile = serialize_user(user, workshop_codes, operation_node_codes)
    # 文员查阅档案是岗位能力，不写入可配置的账户授权。
    if user.role == "production" and user.position == "clerk" and user.department_code in CATALOG_DEPARTMENTS:
        profile["permissions"].append(WORKSHOP_CATALOG_VIEW)
    return profile


def login_user(username: str, password: str) -> tuple[dict, str, str]:
    session_token = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    with SessionLocal.begin() as session:
        user = authenticate_user(session, username, password)
        now = utc_now()
        expires_at = now + timedelta(hours=settings.session_expire_hours)
        delete_expired_sessions(session, now)
        session.add(
            UserSession(
                user_id=user.id,
                token_hash=_hash_token(session_token),
                csrf_token=csrf_token,
                expires_at=expires_at,
                idle_expires_at=min(now + idle_timeout, expires_at),
            )
        )
        profile = _session_profile(user, account_workshop_codes(session, user), account_operation_codes(session, user))
    return profile, session_token, csrf_token


def revoke_user_session(authenticated: AuthenticatedSession) -> None:
    with SessionLocal.begin() as session:
        delete_session(session, authenticated.session_id)


def resolve_session(session_token: str | None) -> AuthenticatedSession:
    if not session_token:
        raise InvalidSession
    with SessionLocal() as session:
        result = find_session_user(session, _hash_token(session_token))
        if result is None:
            raise InvalidSession
        user_session, user, workshop_codes, operation_node_codes = result
        if not user.enabled or user.deleted_at is not None:
            raise InvalidSession
        if min(user_session.expires_at, user_session.idle_expires_at) <= utc_now():
            raise ExpiredSession
        return AuthenticatedSession(
            session_id=user_session.id,
            profile=_session_profile(user, workshop_codes, operation_node_codes),
            csrf_token=user_session.csrf_token,
            expires_at=user_session.expires_at,
            idle_expires_at=user_session.idle_expires_at,
        )


def refresh_session_activity(authenticated: AuthenticatedSession) -> None:
    now = utc_now()
    deadline = min(now + idle_timeout, authenticated.expires_at)
    renewal_cutoff = deadline - renewal_interval
    if not now < authenticated.idle_expires_at <= renewal_cutoff:
        return
    with SessionLocal.begin() as session:
        extend_session_idle_deadline(
            session, authenticated.session_id, now=now, deadline=deadline, renewal_cutoff=renewal_cutoff,
        )
