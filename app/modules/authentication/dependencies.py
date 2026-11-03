from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.authentication.models import User, UserSession
from app.modules.authentication.services import (
    get_active_session,
    verify_csrf_token,
)

SESSION_COOKIE_NAME = "loja_session"
CSRF_COOKIE_NAME = "loja_csrf"


def get_current_session(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> UserSession:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)

    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação necessária.",
        )

    user_session = get_active_session(db, session_token)

    if user_session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão inválida ou expirada.",
        )

    return user_session


def get_current_user(
    user_session: Annotated[
        UserSession,
        Depends(get_current_session),
    ],
) -> User:
    return user_session.user


def require_csrf(
    request: Request,
    user_session: Annotated[
        UserSession,
        Depends(get_current_session),
    ],
) -> None:
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    csrf_header = request.headers.get("X-CSRF-Token")

    if not csrf_cookie or not csrf_header:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token CSRF necessário.",
        )

    if not compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token CSRF inválido.",
        )

    if not verify_csrf_token(user_session, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token CSRF inválido.",
        )
