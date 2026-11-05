import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password

TEST_PASSWORD = "Test-password-2026!"


def authenticate_customer_user(
    client: TestClient,
    db_session: Session,
    email: str,
    is_superuser: bool,
) -> str:
    user = User(
        name="Usuário de Teste",
        email=email,
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=is_superuser,
    )

    db_session.add(user)
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    return response.json()["csrf_token"]


@pytest.fixture
def customer_admin_client(
    client: TestClient,
    db_session: Session,
) -> tuple[TestClient, str]:
    csrf_token = authenticate_customer_user(
        client,
        db_session,
        "customer-admin@example.com",
        True,
    )

    return client, csrf_token


@pytest.fixture
def customer_regular_client(
    client: TestClient,
    db_session: Session,
) -> tuple[TestClient, str]:
    csrf_token = authenticate_customer_user(
        client,
        db_session,
        "customer-user@example.com",
        False,
    )

    return client, csrf_token


def create_customer(
    client: TestClient,
    csrf_token: str,
    payload: dict | None = None,
):
    data = payload or {"name": "Cliente Exemplo"}

    return client.post(
        "/customers",
        json=data,
        headers={"X-CSRF-Token": csrf_token},
    )


def update_customer(
    client: TestClient,
    csrf_token: str,
    customer_id: int,
    payload: dict,
):
    return client.patch(
        f"/customers/{customer_id}",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )


def test_customer_routes_require_authentication(
    client: TestClient,
) -> None:
    responses = [
        client.get("/customers"),
        client.get("/customers/1"),
        client.post("/customers", json={"name": "Cliente"}),
        client.patch("/customers/1", json={"name": "Cliente"}),
    ]

    assert all(response.status_code == 401 for response in responses)


def test_customer_routes_require_superuser(
    customer_regular_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_regular_client
    headers = {"X-CSRF-Token": csrf_token}

    responses = [
        client.get("/customers"),
        client.get("/customers/1"),
        client.post(
            "/customers",
            json={"name": "Cliente"},
            headers=headers,
        ),
        client.patch(
            "/customers/1",
            json={"name": "Cliente"},
            headers=headers,
        ),
    ]

    assert all(response.status_code == 403 for response in responses)
    assert all(
        response.json()["detail"] == "Acesso permitido somente a administradores."
        for response in responses
    )


@pytest.mark.parametrize("method", ["POST", "PATCH"])
def test_customer_write_requires_csrf(
    customer_admin_client: tuple[TestClient, str],
    method: str,
) -> None:
    client, _ = customer_admin_client

    response = client.request(
        method,
        "/customers" if method == "POST" else "/customers/1",
        json={"name": "Cliente"},
    )

    assert response.status_code == 403


def test_create_customer(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    response = create_customer(
        client,
        csrf_token,
        {
            "name": "  Ricardo Cliente  ",
            "email": "  CLIENTE@EXAMPLE.COM  ",
            "phone": "  61999999999  ",
            "document_number": "  12345678900  ",
            "addresses": [
                {
                    "postal_code": " 70000000 ",
                    "street": "  Rua de Teste  ",
                    "number": " 10 ",
                    "complement": "  Apto 2 ",
                    "neighborhood": "  Centro ",
                    "city": " Brasília ",
                    "state": " df ",
                    "is_default": True,
                }
            ],
        },
    )

    assert response.status_code == 201, response.json()

    data = response.json()
    assert data["name"] == "Ricardo Cliente"
    assert data["email"] == "cliente@example.com"
    assert data["phone"] == "61999999999"
    assert data["document_number"] == "12345678900"
    assert data["is_active"] is True
    assert len(data["addresses"]) == 1
    assert data["addresses"][0]["street"] == "Rua de Teste"
    assert data["addresses"][0]["state"] == "DF"
    assert data["addresses"][0]["country"] == "BR"
    assert data["addresses"][0]["is_default"] is True


def test_create_customer_without_address(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    response = create_customer(
        client,
        csrf_token,
        {"name": "Cliente sem Endereço"},
    )

    assert response.status_code == 201
    assert response.json()["addresses"] == []


def test_create_customer_rejects_duplicate_email(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    first = create_customer(
        client,
        csrf_token,
        {
            "name": "Primeiro Cliente",
            "email": "duplicado@example.com",
        },
    )
    second = create_customer(
        client,
        csrf_token,
        {
            "name": "Segundo Cliente",
            "email": "duplicado@example.com",
        },
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_list_customers_supports_search_and_pagination(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    first = create_customer(
        client,
        csrf_token,
        {"name": "Ana Silva"},
    )
    second = create_customer(
        client,
        csrf_token,
        {"name": "Ana Souza"},
    )
    create_customer(
        client,
        csrf_token,
        {"name": "Bruno Costa"},
    )

    assert first.status_code == 201
    assert second.status_code == 201

    response = client.get(
        "/customers",
        params={"search": "Ana", "offset": 0, "limit": 1},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "Ana Silva"


def test_list_customers_filters_active_status(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    active = create_customer(
        client,
        csrf_token,
        {"name": "Cliente Ativo"},
    )
    inactive = create_customer(
        client,
        csrf_token,
        {"name": "Cliente Inativo"},
    )

    assert active.status_code == 201
    assert inactive.status_code == 201

    update_response = update_customer(
        client,
        csrf_token,
        inactive.json()["id"],
        {"is_active": False},
    )

    assert update_response.status_code == 200

    response = client.get(
        "/customers",
        params={"is_active": False},
    )

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == ["Cliente Inativo"]


def test_get_customer(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    created = create_customer(
        client,
        csrf_token,
        {"name": "Cliente Consultado"},
    )

    response = client.get(f"/customers/{created.json()['id']}")

    assert response.status_code == 200
    assert response.json()["name"] == "Cliente Consultado"


def test_get_customer_not_found(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, _ = customer_admin_client

    response = client.get("/customers/99999")

    assert response.status_code == 404


def test_update_customer(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    created = create_customer(
        client,
        csrf_token,
        {
            "name": "Nome Original",
            "email": "original@example.com",
        },
    )

    response = update_customer(
        client,
        csrf_token,
        created.json()["id"],
        {
            "name": "  Nome Atualizado  ",
            "email": "ATUALIZADO@EXAMPLE.COM",
            "phone": "61988887777",
        },
    )

    assert response.status_code == 200

    data = response.json()
    assert data["name"] == "Nome Atualizado"
    assert data["email"] == "atualizado@example.com"
    assert data["phone"] == "61988887777"


def test_update_customer_rejects_duplicate_email(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    first = create_customer(
        client,
        csrf_token,
        {
            "name": "Primeiro Cliente",
            "email": "primeiro@example.com",
        },
    )
    second = create_customer(
        client,
        csrf_token,
        {
            "name": "Segundo Cliente",
            "email": "segundo@example.com",
        },
    )

    assert first.status_code == 201
    assert second.status_code == 201

    response = update_customer(
        client,
        csrf_token,
        second.json()["id"],
        {"email": "primeiro@example.com"},
    )

    assert response.status_code == 409


def test_update_customer_rejects_empty_payload(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    response = update_customer(
        client,
        csrf_token,
        1,
        {},
    )

    assert response.status_code == 422


def test_create_customer_rejects_blank_name(
    customer_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = customer_admin_client

    response = create_customer(
        client,
        csrf_token,
        {"name": "   "},
    )

    assert response.status_code == 422
