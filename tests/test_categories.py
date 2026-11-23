import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.products.models import Product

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
        "category-admin@example.com",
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
        "category-user@example.com",
        False,
    )

    return client, csrf_token


def create_category(
    client: TestClient,
    csrf_token: str,
    payload: dict | None = None,
):
    data = payload or {"name": "Categoria Exemplo"}

    return client.post(
        "/categories",
        json=data,
        headers={"X-CSRF-Token": csrf_token},
    )


def update_category(
    client: TestClient,
    csrf_token: str,
    category_id: int,
    payload: dict,
):
    return client.patch(
        f"/categories/{category_id}",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )


def test_category_routes_require_authentication(
    client: TestClient,
) -> None:
    responses = [
        client.get("/categories"),
        client.get("/categories/1"),
        client.post(
            "/categories",
            json={"name": "Categoria"},
        ),
        client.patch(
            "/categories/1",
            json={"name": "Categoria"},
        ),
        client.delete("/categories/1"),
    ]

    assert all(response.status_code == 401 for response in responses)


def test_category_routes_require_superuser(
    regular_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = regular_client
    headers = {"X-CSRF-Token": csrf_token}

    responses = [
        client.get("/categories"),
        client.get("/categories/1"),
        client.post(
            "/categories",
            json={"name": "Categoria"},
            headers=headers,
        ),
        client.patch(
            "/categories/1",
            json={"name": "Categoria"},
            headers=headers,
        ),
        client.delete(
            "/categories/1",
            headers=headers,
        ),
    ]

    assert all(response.status_code == 403 for response in responses)

    assert all(
        response.json()["detail"] == "Acesso permitido somente a administradores."
        for response in responses
    )


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
def test_category_write_requires_csrf(
    admin_client: tuple[TestClient, str],
    method: str,
) -> None:
    client, _ = admin_client

    response = client.request(
        method,
        "/categories" if method == "POST" else "/categories/1",
        json={"name": "Categoria"},
    )

    assert response.status_code == 403


def test_create_category(
    admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = admin_client

    response = create_category(
        client,
        csrf_token,
        {
            "name": "  Calçados  ",
            "description": "  Tênis, sapatos e botas  ",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == 1
    assert data["name"] == "Calçados"
    assert data["description"] == "Tênis, sapatos e botas"
    assert data["parent_id"] is None
    assert data["is_active"] is True
    assert data["created_at"] is not None
    assert data["updated_at"] is not None

    event = db_session.scalar(
        select(CatalogSyncOutboxEvent).where(
            CatalogSyncOutboxEvent.entity_type == "category",
            CatalogSyncOutboxEvent.source_id == "category:1",
        )
    )
    assert event is not None
    assert event.status == "pending"
    assert event.sequence_number == 1
    assert event.payload["name"] == "Calçados"
    assert event.payload["parent"] is None


def test_create_category_rejects_blank_name(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    response = create_category(
        client,
        csrf_token,
        {"name": "   "},
    )

    assert response.status_code == 422


def test_get_category(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client
    created = create_category(client, csrf_token)

    category_id = created.json()["id"]

    response = client.get(f"/categories/{category_id}")

    assert response.status_code == 200
    assert response.json()["name"] == "Categoria Exemplo"


def test_get_nonexistent_category(
    admin_client: tuple[TestClient, str],
) -> None:
    client, _ = admin_client

    response = client.get("/categories/999")

    assert response.status_code == 404


def test_list_categories_with_search_and_status_filter(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    create_category(
        client,
        csrf_token,
        {"name": "Calçados"},
    )
    second = create_category(
        client,
        csrf_token,
        {"name": "Calçados Esportivos"},
    )
    create_category(
        client,
        csrf_token,
        {"name": "Acessórios"},
    )

    update_category(
        client,
        csrf_token,
        second.json()["id"],
        {"is_active": False},
    )

    response = client.get("/categories?search=Calçados&is_active=true")

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["name"] == "Calçados"


def test_update_category(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client
    created = create_category(client, csrf_token)

    category_id = created.json()["id"]

    response = update_category(
        client,
        csrf_token,
        category_id,
        {
            "name": "  Moda Masculina  ",
            "description": "Roupas masculinas",
        },
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Moda Masculina"
    assert response.json()["description"] == "Roupas masculinas"


def test_update_category_rejects_empty_payload(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client
    created = create_category(client, csrf_token)

    response = update_category(
        client,
        csrf_token,
        created.json()["id"],
        {},
    )

    assert response.status_code == 422


def test_create_subcategory(
    admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = admin_client

    parent = create_category(
        client,
        csrf_token,
        {"name": "Calçados"},
    )

    response = create_category(
        client,
        csrf_token,
        {
            "name": "Tênis",
            "parent_id": parent.json()["id"],
        },
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Tênis"
    assert response.json()["parent_id"] == parent.json()["id"]

    child_event = db_session.scalar(
        select(CatalogSyncOutboxEvent).where(
            CatalogSyncOutboxEvent.entity_type == "category",
            CatalogSyncOutboxEvent.source_id
            == f"category:{response.json()['id']}",
        )
    )
    assert child_event is not None
    assert child_event.payload["parent"] == {
        "source_id": f"category:{parent.json()['id']}"
    }


def test_create_category_rejects_invalid_parent(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    response = create_category(
        client,
        csrf_token,
        {
            "name": "Tênis",
            "parent_id": 999,
        },
    )

    assert response.status_code == 404


def test_create_category_rejects_inactive_parent(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    parent = create_category(client, csrf_token)

    update_category(
        client,
        csrf_token,
        parent.json()["id"],
        {"is_active": False},
    )

    response = create_category(
        client,
        csrf_token,
        {
            "name": "Subcategoria",
            "parent_id": parent.json()["id"],
        },
    )

    assert response.status_code == 404


def test_category_cannot_be_its_own_parent(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client
    created = create_category(client, csrf_token)

    category_id = created.json()["id"]

    response = update_category(
        client,
        csrf_token,
        category_id,
        {"parent_id": category_id},
    )

    assert response.status_code == 409


def test_category_cannot_create_circular_hierarchy(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    category_a = create_category(
        client,
        csrf_token,
        {"name": "Categoria A"},
    )

    category_b = create_category(
        client,
        csrf_token,
        {
            "name": "Categoria B",
            "parent_id": category_a.json()["id"],
        },
    )

    category_c = create_category(
        client,
        csrf_token,
        {
            "name": "Categoria C",
            "parent_id": category_b.json()["id"],
        },
    )

    response = update_category(
        client,
        csrf_token,
        category_a.json()["id"],
        {"parent_id": category_c.json()["id"]},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Uma categoria não pode ser descendente de si mesma."
    )


def test_cannot_deactivate_category_with_active_children(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    parent = create_category(client, csrf_token)

    create_category(
        client,
        csrf_token,
        {
            "name": "Subcategoria",
            "parent_id": parent.json()["id"],
        },
    )

    response = update_category(
        client,
        csrf_token,
        parent.json()["id"],
        {"is_active": False},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Não é possível desativar uma categoria que possui subcategorias ativas."
    )


def test_deactivate_category(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client
    created = create_category(client, csrf_token)

    category_id = created.json()["id"]

    response = update_category(
        client,
        csrf_token,
        category_id,
        {"is_active": False},
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False

    inactive_response = client.get("/categories?is_active=false")

    assert inactive_response.status_code == 200
    assert len(inactive_response.json()) == 1
    assert inactive_response.json()[0]["id"] == category_id


def test_cannot_reactivate_child_under_inactive_parent(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    parent = create_category(client, csrf_token)

    child = create_category(
        client,
        csrf_token,
        {
            "name": "Subcategoria",
            "parent_id": parent.json()["id"],
        },
    )

    update_category(
        client,
        csrf_token,
        child.json()["id"],
        {"is_active": False},
    )

    update_category(
        client,
        csrf_token,
        parent.json()["id"],
        {"is_active": False},
    )

    response = update_category(
        client,
        csrf_token,
        child.json()["id"],
        {"is_active": True},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == ("A hierarquia possui uma categoria inativa.")


def test_update_nonexistent_category(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    response = update_category(
        client,
        csrf_token,
        999,
        {"name": "Categoria"},
    )

    assert response.status_code == 404


def test_cannot_delete_category_after_sync_event_queued(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    created = create_category(client, csrf_token)
    category_id = created.json()["id"]

    response = client.delete(
        f"/categories/{category_id}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Esta categoria possui histórico de sincronização. "
        "Desative-a em vez de excluí-la."
    )

    get_response = client.get(f"/categories/{category_id}")
    assert get_response.status_code == 200


def test_cannot_delete_category_with_subcategories(
    admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = admin_client

    parent = create_category(client, csrf_token)

    create_category(
        client,
        csrf_token,
        {
            "name": "Subcategoria",
            "parent_id": parent.json()["id"],
        },
    )

    response = client.delete(
        f"/categories/{parent.json()['id']}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Não é possível excluir uma categoria que possui subcategorias."
    )


def test_cannot_delete_category_with_products(
    admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = admin_client

    created = create_category(client, csrf_token)
    category_id = created.json()["id"]

    db_session.add(
        Product(
            name="Produto vinculado",
            category_id=category_id,
            base_price=25,
        )
    )
    db_session.commit()

    response = client.delete(
        f"/categories/{category_id}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Não é possível excluir uma categoria que possui produtos associados."
    )

    get_response = client.get(f"/categories/{category_id}")
    assert get_response.status_code == 200
