import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password
from app.modules.products.models import Product, ProductVariant
from app.modules.suppliers.models import SupplierVariant

TEST_PASSWORD = "Test-password-2026!"


def authenticate_user(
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
def admin_client(
    client: TestClient,
    db_session: Session,
) -> tuple[TestClient, str]:
    csrf_token = authenticate_user(
        client,
        db_session,
        "supplier-admin@example.com",
        True,
    )

    return client, csrf_token


@pytest.fixture
def regular_client(
    client: TestClient,
    db_session: Session,
) -> tuple[TestClient, str]:
    csrf_token = authenticate_user(
        client,
        db_session,
        "supplier-user@example.com",
        False,
    )

    return client, csrf_token


def create_supplier(
    client: TestClient,
    csrf_token: str,
    payload: dict | None = None,
):
    data = payload or {
        "name": "Fornecedor Exemplo",
        "email": "contato@example.com",
        "phone": "61999999999",
        "state": "DF",
        "default_lead_time_days": 5,
    }

    return client.post(
        "/suppliers",
        json=data,
        headers={"X-CSRF-Token": csrf_token},
    )


def test_supplier_routes_require_authentication(
    client: TestClient,
) -> None:
    responses = [
        client.get("/suppliers"),
        client.get("/suppliers/1"),
        client.post(
            "/suppliers",
            json={"name": "Fornecedor"},
        ),
        client.patch(
            "/suppliers/1",
            json={"name": "Fornecedor"},
        ),
        client.delete("/suppliers/1"),
    ]

    assert all(response.status_code == 401 for response in responses)


def test_supplier_routes_require_superuser(
    regular_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = regular_client
    headers = {"X-CSRF-Token": csrf_token}

    responses = [
        client.get("/suppliers"),
        client.get("/suppliers/1"),
        client.post(
            "/suppliers",
            json={"name": "Fornecedor"},
            headers=headers,
        ),
        client.patch(
            "/suppliers/1",
            json={"name": "Fornecedor"},
            headers=headers,
        ),
        client.delete(
            "/suppliers/1",
            headers=headers,
        ),
    ]

    assert all(response.status_code == 403 for response in responses)

    assert all(
        response.json()["detail"]
        == "Acesso permitido somente a administradores."
        for response in responses
    )


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
def test_supplier_write_requires_csrf(
    admin_client: tuple[TestClient, str],
    method: str,
) -> None:
    client, _ = admin_client

    response = client.request(
        method,
        "/suppliers" if method == "POST" else "/suppliers/1",
        json={"name": "Fornecedor"},
    )

    assert response.status_code == 403


def test_create_supplier(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    response = create_supplier(
        client,
        csrf_token,
        {
            "name": "  Fornecedor Exemplo  ",
            "document_number": "12.345.678/0001-90",
            "email": "contato@example.com",
            "phone": "61999999999",
            "state": "df",
            "default_lead_time_days": 5,
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == 1
    assert data["name"] == "Fornecedor Exemplo"
    assert data["document_number"] == "12345678000190"
    assert data["state"] == "DF"
    assert data["default_lead_time_days"] == 5
    assert data["is_active"] is True
    assert data["created_at"] is not None
    assert data["updated_at"] is not None


def test_get_supplier(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client
    created = create_supplier(client, csrf_token)

    supplier_id = created.json()["id"]

    response = client.get(f"/suppliers/{supplier_id}")

    assert response.status_code == 200
    assert response.json()["name"] == "Fornecedor Exemplo"


def test_list_suppliers(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    create_supplier(
        client,
        csrf_token,
        {"name": "Fornecedor A"},
    )
    create_supplier(
        client,
        csrf_token,
        {"name": "Fornecedor B"},
    )

    response = client.get("/suppliers")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["name"] == "Fornecedor A"


def test_list_suppliers_with_active_filter(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    created = create_supplier(client, csrf_token)
    supplier_id = created.json()["id"]

    client.patch(
        f"/suppliers/{supplier_id}",
        json={"is_active": False},
        headers={"X-CSRF-Token": csrf_token},
    )

    active_response = client.get("/suppliers?is_active=true")
    inactive_response = client.get("/suppliers?is_active=false")

    assert active_response.status_code == 200
    assert inactive_response.status_code == 200
    assert active_response.json() == []
    assert len(inactive_response.json()) == 1


def test_update_supplier(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client
    created = create_supplier(client, csrf_token)
    supplier_id = created.json()["id"]

    response = client.patch(
        f"/suppliers/{supplier_id}",
        json={
            "name": "Fornecedor Atualizado",
            "state": "SP",
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Fornecedor Atualizado"
    assert response.json()["state"] == "SP"


def test_deactivate_supplier(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client
    created = create_supplier(client, csrf_token)
    supplier_id = created.json()["id"]

    response = client.patch(
        f"/suppliers/{supplier_id}",
        json={"is_active": False},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False

    get_response = client.get(f"/suppliers/{supplier_id}")

    assert get_response.status_code == 200


def test_duplicate_supplier_document_returns_conflict(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    first = create_supplier(
        client,
        csrf_token,
        {
            "name": "Fornecedor A",
            "document_number": "12.345.678/0001-90",
        },
    )

    second = create_supplier(
        client,
        csrf_token,
        {
            "name": "Fornecedor B",
            "document_number": "12345678000190",
        },
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_supplier_not_found(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    get_response = client.get("/suppliers/999")

    patch_response = client.patch(
        "/suppliers/999",
        json={"name": "Fornecedor"},
        headers={"X-CSRF-Token": csrf_token},
    )
    delete_response = client.delete(
        "/suppliers/999",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert get_response.status_code == 404
    assert patch_response.status_code == 404
    assert delete_response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "   "},
        {"name": "Fornecedor", "email": "email-invalido"},
        {"name": "Fornecedor", "default_lead_time_days": -1},
        {"name": "Fornecedor", "state": "1!"},
    ],
)
def test_create_invalid_supplier(
    admin_client: tuple[TestClient, str],
    payload: dict,
) -> None:
    client, csrf_token = admin_client

    response = create_supplier(client, csrf_token, payload)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": None},
        {"is_active": None},
        {"default_lead_time_days": -1},
    ],
)
def test_update_invalid_supplier(
    admin_client: tuple[TestClient, str],
    payload: dict,
) -> None:
    client, csrf_token = admin_client
    created = create_supplier(client, csrf_token)
    supplier_id = created.json()["id"]

    response = client.patch(
        f"/suppliers/{supplier_id}",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 422



def test_delete_supplier_without_offers(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    created = create_supplier(client, csrf_token)
    supplier_id = created.json()["id"]

    response = client.delete(
        f"/suppliers/{supplier_id}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 204

    get_response = client.get(f"/suppliers/{supplier_id}")
    assert get_response.status_code == 404


def test_cannot_delete_supplier_with_product_offers(
    admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = admin_client

    created = create_supplier(client, csrf_token)
    supplier_id = created.json()["id"]

    product = Product(
        name="Produto vinculado",
        base_price=25,
    )
    db_session.add(product)
    db_session.flush()

    variant = ProductVariant(
        product_id=product.id,
        sku="KHD-SUPPLIER-DELETE-001",
    )
    db_session.add(variant)
    db_session.flush()

    db_session.add(
        SupplierVariant(
            supplier_id=supplier_id,
            variant_id=variant.id,
        )
    )
    db_session.commit()

    response = client.delete(
        f"/suppliers/{supplier_id}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Não é possível excluir um fornecedor "
        "que possui ofertas de produtos associadas."
    )

    get_response = client.get(f"/suppliers/{supplier_id}")
    assert get_response.status_code == 200
