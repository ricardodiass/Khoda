from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password
from app.modules.brands.models import Brand
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.products.models import Product

TEST_PASSWORD = "Test-password-2026!"


def login_user(
    client: TestClient,
    db: Session,
    *,
    is_superuser: bool = True,
) -> str:
    user = User(
        name="Administrador Khoda",
        email="brands-admin@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=is_superuser,
    )
    db.add(user)
    db.commit()

    response = client.post(
        "/auth/login",
        json={"email": "brands-admin@example.com", "password": TEST_PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def create_brand(
    client: TestClient,
    csrf_token: str,
    name: str = "Marca Exemplo",
):
    return client.post(
        "/brands",
        json={"name": name},
        headers={"X-CSRF-Token": csrf_token},
    )


def test_brand_routes_require_authentication(client: TestClient) -> None:
    responses = [
        client.get("/brands"),
        client.get("/brands/1"),
        client.post("/brands", json={"name": "Marca"}),
        client.patch("/brands/1", json={"name": "Marca"}),
    ]

    assert all(response.status_code == 401 for response in responses)


def test_brand_routes_require_superuser(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_user(client, db_session, is_superuser=False)
    headers = {"X-CSRF-Token": csrf_token}

    responses = [
        client.get("/brands"),
        client.get("/brands/1"),
        client.post("/brands", json={"name": "Marca"}, headers=headers),
        client.patch("/brands/1", json={"name": "Marca"}, headers=headers),
    ]

    assert all(response.status_code == 403 for response in responses)


def test_brand_writes_require_csrf(
    client: TestClient,
    db_session: Session,
) -> None:
    login_user(client, db_session)

    post_response = client.post("/brands", json={"name": "Marca"})
    patch_response = client.patch("/brands/1", json={"name": "Marca"})

    assert post_response.status_code == 403
    assert patch_response.status_code == 403


def test_create_brand_normalizes_name_and_slug(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_user(client, db_session)

    response = create_brand(client, csrf_token, "  Calçados São João  ")

    assert response.status_code == 201
    assert response.json()["id"] == 1
    assert response.json()["name"] == "Calçados São João"
    assert response.json()["slug"] == "calcados-sao-joao"
    assert response.json()["is_active"] is True

    event = db_session.scalar(
        select(CatalogSyncOutboxEvent).where(
            CatalogSyncOutboxEvent.entity_type == "brand",
            CatalogSyncOutboxEvent.source_id == "brand:1",
        )
    )
    assert event is not None
    assert event.status == "pending"
    assert event.sequence_number == 1
    assert event.payload["name"] == "Calçados São João"
    assert event.payload["slug"] == "calcados-sao-joao"


def test_brand_list_supports_search_and_active_filter(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_user(client, db_session)
    first = create_brand(client, csrf_token, "Marca Alfa")
    second = create_brand(client, csrf_token, "Marca Beta")
    second_id = second.json()["id"]

    client.patch(
        f"/brands/{second_id}",
        json={"is_active": False},
        headers={"X-CSRF-Token": csrf_token},
    )

    active = client.get("/brands?is_active=true&search=Alfa")
    inactive = client.get("/brands?is_active=false")

    assert first.status_code == 201
    assert active.status_code == 200
    assert [brand["name"] for brand in active.json()] == ["Marca Alfa"]
    assert inactive.status_code == 200
    assert [brand["id"] for brand in inactive.json()] == [second_id]


def test_get_brand_and_not_found(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_user(client, db_session)
    created = create_brand(client, csrf_token)

    found = client.get(f"/brands/{created.json()['id']}")
    missing = client.get("/brands/999")

    assert found.status_code == 200
    assert found.json()["slug"] == "marca-exemplo"
    assert missing.status_code == 404


def test_renaming_brand_keeps_external_slug_stable(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_user(client, db_session)
    created = create_brand(client, csrf_token)
    brand_id = created.json()["id"]

    response = client.patch(
        f"/brands/{brand_id}",
        json={"name": "Marca Renomeada"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200
    assert response.json()["id"] == brand_id
    assert response.json()["name"] == "Marca Renomeada"
    assert response.json()["slug"] == "marca-exemplo"

    events = list(
        db_session.scalars(
            select(CatalogSyncOutboxEvent)
            .where(
                CatalogSyncOutboxEvent.entity_type == "brand",
                CatalogSyncOutboxEvent.source_id == f"brand:{brand_id}",
            )
            .order_by(CatalogSyncOutboxEvent.sequence_number)
        ).all()
    )

    assert len(events) == 2
    assert events[1].sequence_number == 2
    assert events[1].payload["name"] == "Marca Renomeada"
    assert events[1].payload["slug"] == "marca-exemplo"


def test_duplicate_brand_slug_returns_conflict(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_user(client, db_session)
    first = create_brand(client, csrf_token, "Calçados São João")
    second = create_brand(client, csrf_token, "Calcados Sao Joao")

    assert first.status_code == 201
    assert second.status_code == 409


def test_deactivation_preserves_brand_and_product_relationship(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_user(client, db_session)
    created = create_brand(client, csrf_token)
    brand_id = created.json()["id"]
    brand = db_session.get(Brand, brand_id)
    assert brand is not None

    product = Product(
        name="Produto de teste",
        brand_id=brand.id,
        base_price=10,
    )
    db_session.add(product)
    db_session.commit()

    deactivated = client.patch(
        f"/brands/{brand_id}",
        json={"is_active": False},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert db_session.get(Brand, brand_id) is not None
    stored_product = db_session.scalar(select(Product).where(Product.id == product.id))
    assert stored_product is not None
    assert stored_product.brand_id == brand_id


def test_brand_schemas_reject_blank_names_and_empty_updates(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_user(client, db_session)
    headers = {"X-CSRF-Token": csrf_token}

    blank = client.post("/brands", json={"name": "   "}, headers=headers)
    empty_update = client.patch("/brands/1", json={}, headers=headers)
    null_status = client.patch(
        "/brands/1",
        json={"is_active": None},
        headers=headers,
    )

    assert blank.status_code == 422
    assert empty_update.status_code == 422
    assert null_status.status_code == 422
