from datetime import UTC, datetime, timedelta
from hmac import compare_digest

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.modules.authentication.models import User, UserSession
from app.modules.authentication.security import (
    generate_token,
    hash_token,
    verify_password,
)

SESSION_DURATION = timedelta(hours=12)


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> User | None:
    normalized_email = email.strip().lower()

    user = db.scalar(
        select(User).where(User.email == normalized_email)
    )

    if user is None or not user.is_active:
        return None

    if not verify_password(password, user.password_hash):
        return None

    return user


def create_user_session(
    db: Session,
    user: User,
) -> tuple[UserSession, str, str]:
    session_token = generate_token()
    csrf_token = generate_token()

    user_session = UserSession(
        user_id=user.id,
        token_hash=hash_token(session_token),
        csrf_token_hash=hash_token(csrf_token),
        expires_at=datetime.now(UTC) + SESSION_DURATION,
    )

    db.add(user_session)
    db.flush()

    return user_session, session_token, csrf_token


def get_active_session(
    db: Session,
    session_token: str,
) -> UserSession | None:
    current_time = datetime.now(UTC)

    user_session = db.scalar(
        select(UserSession)
        .options(joinedload(UserSession.user))
        .where(
            UserSession.token_hash == hash_token(session_token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > current_time,
        )
    )

    if user_session is None or not user_session.user.is_active:
        return None

    return user_session


def verify_csrf_token(
    user_session: UserSession,
    csrf_token: str,
) -> bool:
    received_hash = hash_token(csrf_token)

    return compare_digest(
        received_hash,
        user_session.csrf_token_hash,
    )


def revoke_user_session(user_session: UserSession) -> None:
    if user_session.revoked_at is None:
        user_session.revoked_at = datetime.now(UTC)
