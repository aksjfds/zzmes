from typing import Annotated

from core.auth_dependencies import get_csrf_session, get_optional_current_session
from core.config import get_settings
from fastapi import APIRouter, Depends, HTTPException, Response
from modules.identity.api import (
    AuthenticatedSession,
    department_login_options,
    login_user,
    revoke_user_session,
)
from schemas.user import (
    CurrentUserResponse,
    LoginDepartmentOption,
    LoginPayload,
    LoginResponse,
    MessageResponse,
)

router = APIRouter(tags=["auth"])
settings = get_settings()


@router.get("/login-options", response_model=list[LoginDepartmentOption])
def login_options(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return department_login_options()


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginPayload, response: Response):
    try:
        user, session_token, csrf_token = login_user(
            username=payload.username.strip(),
            password=payload.password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    max_age = settings.session_expire_hours * 60 * 60
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )
    return {"data": user, "csrfToken": csrf_token}


@router.get(
    "/current_user",
    response_model=CurrentUserResponse,
    response_model_exclude_none=True,
)
def current_user(response: Response, session: Annotated[AuthenticatedSession | None, Depends(get_optional_current_session)]):
    response.headers["Cache-Control"] = "no-store"
    if session is None:
        return {"data": None}
    return {"data": session.profile, "csrfToken": session.csrf_token}


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    session: Annotated[AuthenticatedSession, Depends(get_csrf_session)],
):
    revoke_user_session(session)
    response.delete_cookie(
        settings.session_cookie_name,
        path="/",
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return {"message": "已退出登录"}
