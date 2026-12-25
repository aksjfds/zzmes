from secrets import compare_digest
from typing import Annotated

from core.config import get_settings
from fastapi import Depends, HTTPException, Request, status
from modules.identity.api import (
    AuthenticatedSession,
    ExpiredSession,
    InvalidSession,
    refresh_session_activity,
    resolve_session,
)

settings = get_settings()


def get_authenticated_session(request: Request) -> AuthenticatedSession:
    try:
        return resolve_session(request.cookies.get(settings.session_cookie_name))
    except ExpiredSession as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="登录会话已过期"
        ) from exc
    except InvalidSession as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录或登录已过期"
        ) from exc


CurrentSession = Annotated[AuthenticatedSession, Depends(get_authenticated_session)]


def get_optional_current_session(request: Request) -> AuthenticatedSession | None:
    try:
        session = get_authenticated_session(request)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            return None
        raise
    refresh_session_activity(session)
    return session


def get_current_user(session: CurrentSession) -> dict:
    refresh_session_activity(session)
    return session.profile


def get_csrf_session(request: Request, session: CurrentSession) -> AuthenticatedSession:
    token = request.headers.get("X-CSRF-Token")
    if not token or not compare_digest(session.csrf_token.encode(), token.encode()):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF 校验失败")
    return session


def require_csrf(session: Annotated[AuthenticatedSession, Depends(get_csrf_session)]) -> dict:
    return get_current_user(session)
