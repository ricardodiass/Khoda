from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.modules.authentication.dependencies import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    get_current_session,
    get_current_user,
    require_csrf,
)
from app.modules.authentication.models import User, UserSession
from app.modules.authentication.schemas import (
    AuthenticatedUserResponse,
    LoginRequest,
    LoginResponse,
    MessageResponse,
)
from app.modules.authentication.services import (
    SESSION_DURATION,
    authenticate_user,
    create_user_session,
    revoke_user_session,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentSession = Annotated[
    UserSession,
    Depends(get_current_session),
]
CurrentUser = Annotated[
    User,
    Depends(get_current_user),
]

COOKIE_SECURE = settings.environment == "production"
COOKIE_MAX_AGE = int(SESSION_DURATION.total_seconds())


@router.post(
    "/login",
    response_model=LoginResponse,
)
def login(
    payload: LoginRequest,
    response: Response,
    db: DatabaseSession,
) -> LoginResponse:
    user = authenticate_user(
        db,
        str(payload.email),
        payload.password.get_secret_value(),
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos.",
        )

    _, session_token, csrf_token = create_user_session(db, user)
    db.commit()

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )

    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=COOKIE_MAX_AGE,
        httponly=False,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )

    return LoginResponse(
        csrf_token=csrf_token,
        user=AuthenticatedUserResponse.model_validate(user),
    )


@router.get(
    "/me",
    response_model=AuthenticatedUserResponse,
)
def get_authenticated_user(user: CurrentUser) -> User:
    return user


@router.post(
    "/logout",
    response_model=MessageResponse,
)
def logout(
    response: Response,
    db: DatabaseSession,
    user_session: CurrentSession,
    _: Annotated[None, Depends(require_csrf)],
) -> MessageResponse:
    revoke_user_session(user_session)
    db.commit()

    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )

    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        secure=COOKIE_SECURE,
        httponly=False,
        samesite="lax",
    )

    return MessageResponse(message="Sessão encerrada com sucesso.")
