import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password

TEST_PASSWORD = "Test-password-2026!"


@pytest.fixture
def authenticated_client(
    client: TestClient,
    db_session: Session,
) -> tuple[TestClient, str]:
    user = User(
        name="Administrador de Teste",
        email="store-admin@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=True,
    )

    db_session.add(user)
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "store-admin@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    return client, response.json()["csrf_token"]


def test_store_settings_requires_authentication(
    client: TestClient,
) -> None:
    get_response = client.get("/store/settings")
    post_response = client.post(
        "/store/settings",
        json={"store_name": "Minha Loja"},
    )
    patch_response = client.patch(
        "/store/settings",
        json={"store_name": "Minha Loja"},
    )

    assert get_response.status_code == 401
    assert post_response.status_code == 401
    assert patch_response.status_code == 401


@pytest.mark.parametrize("method", ["POST", "PATCH"])
def test_store_settings_write_requires_csrf(
    authenticated_client: tuple[TestClient, str],
    method: str,
) -> None:
    client, _ = authenticated_client

    response = client.request(
        method,
        "/store/settings",
        json={"store_name": "Minha Loja"},
    )

    assert response.status_code == 403


def test_store_settings_write_rejects_invalid_csrf(
    authenticated_client: tuple[TestClient, str],
) -> None:
    client, _ = authenticated_client

    response = client.post(
        "/store/settings",
        json={"store_name": "Minha Loja"},
        headers={"X-CSRF-Token": "token-invalido"},
    )

    assert response.status_code == 403


def test_get_store_settings_not_found(
    authenticated_client: tuple[TestClient, str],
) -> None:
    client, _ = authenticated_client
    response = client.get("/store/settings")

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Configurações da loja não encontradas."
    )


def test_create_store_settings(
    authenticated_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = authenticated_client

    response = client.post(
        "/store/settings",
        json={
            "store_name": "Minha Loja",
            "description": "Loja de roupas e tênis",
            "contact_email": "contato@example.com",
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == 1
    assert data["store_name"] == "Minha Loja"
    assert data["currency"] == "BRL"
    assert data["contact_email"] == "contato@example.com"
    assert data["created_at"] is not None
    assert data["updated_at"] is not None


def test_create_duplicate_store_settings(
    authenticated_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = authenticated_client
    headers = {"X-CSRF-Token": csrf_token}
    payload = {"store_name": "Minha Loja"}

    first_response = client.post(
        "/store/settings",
        json=payload,
        headers=headers,
    )
    second_response = client.post(
        "/store/settings",
        json=payload,
        headers=headers,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_update_store_settings(
    authenticated_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = authenticated_client
    headers = {"X-CSRF-Token": csrf_token}

    client.post(
        "/store/settings",
        json={
            "store_name": "Minha Loja",
            "description": "Descrição inicial",
        },
        headers=headers,
    )

    response = client.patch(
        "/store/settings",
        json={
            "store_name": "Minha Nova Loja",
            "description": None,
        },
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["store_name"] == "Minha Nova Loja"
    assert data["description"] is None
    assert data["currency"] == "BRL"


def test_update_store_settings_not_found(
    authenticated_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = authenticated_client

    response = client.patch(
        "/store/settings",
        json={"store_name": "Minha Loja"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"store_name": ""},
        {"store_name": "Minha Loja", "currency": "BR"},
        {"store_name": "Minha Loja", "unknown_field": "valor"},
    ],
)
def test_create_invalid_store_settings(
    authenticated_client: tuple[TestClient, str],
    payload: dict[str, str],
) -> None:
    client, csrf_token = authenticated_client

    response = client.post(
        "/store/settings",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"store_name": None},
        {"currency": None},
    ],
)
def test_update_invalid_store_settings(
    authenticated_client: tuple[TestClient, str],
    payload: dict[str, str | None],
) -> None:
    client, csrf_token = authenticated_client
    headers = {"X-CSRF-Token": csrf_token}

    client.post(
        "/store/settings",
        json={"store_name": "Minha Loja"},
        headers=headers,
    )

    response = client.patch(
        "/store/settings",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 422


def test_get_store_settings_after_creation(
    authenticated_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = authenticated_client

    client.post(
        "/store/settings",
        json={"store_name": "Loja de Moda"},
        headers={"X-CSRF-Token": csrf_token},
    )

    response = client.get("/store/settings")

    assert response.status_code == 200
    assert response.json()["store_name"] == "Loja de Moda"
