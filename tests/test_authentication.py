from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.authentication.models import User, UserSession
from app.modules.authentication.security import hash_password, hash_token

TEST_PASSWORD = "Test-password-2026!"


def create_test_admin(db: Session, is_active: bool = True) -> User:
    user = User(
        name="Administrador de Teste",
        email="admin@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=is_active,
        is_superuser=True,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def login_test_admin(client: TestClient, db: Session) -> dict:
    create_test_admin(db)

    response = client.post(
        "/auth/login",
        json={
            "email": "admin@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    return response.json()


def test_login_success(client: TestClient, db_session: Session) -> None:
    data = login_test_admin(client, db_session)

    assert data["user"]["email"] == "admin@example.com"
    assert data["user"]["is_superuser"] is True
    assert data["csrf_token"]

    session_token = client.cookies.get("loja_session")
    csrf_cookie = client.cookies.get("loja_csrf")

    assert session_token
    assert csrf_cookie == data["csrf_token"]

    session_record = db_session.scalar(
        select(UserSession).where(
            UserSession.token_hash == hash_token(session_token)
        )
    )

    assert session_record is not None
    assert session_record.token_hash != session_token
    assert session_record.csrf_token_hash == hash_token(data["csrf_token"])


def test_login_sets_secure_cookie_attributes(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_admin(client, db_session)

    session_cookie = client.cookies.get("loja_session")
    csrf_cookie = client.cookies.get("loja_csrf")

    assert session_cookie is not None
    assert csrf_cookie is not None
    assert session_cookie != csrf_cookie

def test_login_rejects_wrong_password(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_admin(db_session)

    response = client.post(
        "/auth/login",
        json={
            "email": "admin@example.com",
            "password": "Wrong-password-2026!",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "E-mail ou senha incorretos."


def test_login_rejects_unknown_email(
    client: TestClient,
) -> None:
    response = client.post(
        "/auth/login",
        json={
            "email": "unknown@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "E-mail ou senha incorretos."


def test_login_rejects_inactive_user(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_admin(db_session, is_active=False)

    response = client.post(
        "/auth/login",
        json={
            "email": "admin@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 401


def test_login_rejects_invalid_data(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        json={
            "email": "email-invalido",
            "password": "1234567",
        },
    )

    assert response.status_code == 422


def test_authenticated_user_requires_session(
    client: TestClient,
) -> None:
    response = client.get("/auth/me")

    assert response.status_code == 401


def test_authenticated_user_with_valid_session(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_admin(client, db_session)

    response = client.get("/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == "admin@example.com"


def test_logout_requires_csrf(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_admin(client, db_session)

    response = client.post("/auth/logout")

    assert response.status_code == 403

    authenticated_response = client.get("/auth/me")

    assert authenticated_response.status_code == 200


def test_logout_revokes_session(
    client: TestClient,
    db_session: Session,
) -> None:
    data = login_test_admin(client, db_session)

    session_token = client.cookies.get("loja_session")
    csrf_token = data["csrf_token"]

    session_record = db_session.scalar(
        select(UserSession).where(
            UserSession.token_hash == hash_token(session_token)
        )
    )

    assert session_record is not None

    response = client.post(
        "/auth/logout",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Sessão encerrada com sucesso."
    assert session_record.revoked_at is not None

    authenticated_response = client.get("/auth/me")

    assert authenticated_response.status_code == 401


def test_logout_rejects_invalid_csrf(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_admin(client, db_session)

    response = client.post(
        "/auth/logout",
        headers={"X-CSRF-Token": "invalid-token"},
    )

    assert response.status_code == 403


def test_expired_session_is_rejected(
    client: TestClient,
    db_session: Session,
) -> None:
    user = create_test_admin(db_session)

    session_token = "expired-session-token"
    csrf_token = "expired-csrf-token"

    expired_session = UserSession(
        user_id=user.id,
        token_hash=hash_token(session_token),
        csrf_token_hash=hash_token(csrf_token),
        expires_at=datetime.now(UTC) - timedelta(minutes=5),
    )

    db_session.add(expired_session)
    db_session.commit()

    client.cookies.set("loja_session", session_token)

    response = client.get("/auth/me")

    assert response.status_code == 401
