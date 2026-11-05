from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password
from app.modules.inventory.models import Inventory

TEST_PASSWORD = "Test-password-2026!"


def login_test_user(
    client: TestClient,
    db: Session,
    is_superuser: bool = True,
) -> tuple[str, int]:
    user = User(
        name="Administrador Khoda",
        email="admin@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=is_superuser,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    response = client.post(
        "/auth/login",
        json={
            "email": "admin@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    return response.json()["csrf_token"], user.id


def create_test_variants(
    client: TestClient,
    csrf_token: str,
) -> tuple[int, int]:
    response = client.post(
        "/products",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "name": "Tênis Khoda",
            "base_price": "299.90",
            "variants": [
                {
                    "sku": "KHD-TEN-001",
                    "size": "42",
                    "color": "Preto",
                    "fulfillment_mode": "OWN_STOCK",
                },
                {
                    "sku": "KHD-TEN-002",
                    "size": "40",
                    "color": "Branco",
                    "fulfillment_mode": "SUPPLIER_DIRECT",
                },
            ],
        },
    )

    assert response.status_code == 201

    variants = {
        variant["sku"]: variant["id"] for variant in response.json()["variants"]
    }

    return variants["KHD-TEN-001"], variants["KHD-TEN-002"]


def register_movement(
    client: TestClient,
    csrf_token: str,
    variant_id: int,
    movement_type: str,
    quantity: int,
    reason: str | None = None,
):
    payload = {
        "movement_type": movement_type,
        "quantity": quantity,
    }

    if reason is not None:
        payload["reason"] = reason

    return client.post(
        f"/inventory/{variant_id}/movements",
        headers={"X-CSRF-Token": csrf_token},
        json=payload,
    )


def test_inventory_requires_authentication(client: TestClient) -> None:
    assert client.get("/inventory").status_code == 401
    assert client.get("/inventory/summary").status_code == 401
    assert client.get("/inventory/movements").status_code == 401


def test_inventory_requires_superuser(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_user(client, db_session, is_superuser=False)

    assert client.get("/inventory").status_code == 403
    assert client.get("/inventory/summary").status_code == 403


def test_inventory_movement_requires_csrf(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token, _ = login_test_user(client, db_session)
    variant_id, _ = create_test_variants(client, csrf_token)

    response = client.post(
        f"/inventory/{variant_id}/movements",
        json={
            "movement_type": "IN",
            "quantity": 10,
        },
    )

    assert response.status_code == 403


def test_inventory_lists_own_stock_and_summary(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token, _ = login_test_user(client, db_session)
    create_test_variants(client, csrf_token)

    response = client.get("/inventory")

    assert response.status_code == 200
    assert len(response.json()) == 1

    inventory = response.json()[0]

    assert inventory["variant"]["sku"] == "KHD-TEN-001"
    assert inventory["quantity_on_hand"] == 0
    assert inventory["quantity_reserved"] == 0
    assert inventory["quantity_available"] == 0
    assert inventory["minimum_quantity"] == 0

    summary = client.get("/inventory/summary")

    assert summary.status_code == 200
    assert summary.json() == {
        "total_variants": 1,
        "total_quantity_on_hand": 0,
        "total_quantity_reserved": 0,
        "total_quantity_available": 0,
        "low_stock_variants": 1,
        "out_of_stock_variants": 1,
    }


def test_inventory_registers_movements_and_audit(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token, user_id = login_test_user(client, db_session)
    variant_id, _ = create_test_variants(client, csrf_token)

    movements = [
        ("IN", 10, None),
        ("OUT", 3, None),
        ("RETURN", 2, None),
        ("ADJUSTMENT_OUT", 1, "Avaria identificada"),
    ]

    for movement_type, quantity, reason in movements:
        response = register_movement(
            client,
            csrf_token,
            variant_id,
            movement_type,
            quantity,
            reason,
        )

        assert response.status_code == 201
        assert response.json()["movement_type"] == movement_type
        assert response.json()["created_by_user_id"] == user_id

    inventory = client.get("/inventory").json()[0]

    assert inventory["quantity_on_hand"] == 8
    assert inventory["quantity_available"] == 8

    history = client.get(
        "/inventory/movements",
        params={"variant_id": variant_id},
    )

    assert history.status_code == 200
    assert len(history.json()) == 4
    assert history.json()[0]["movement_type"] == "ADJUSTMENT_OUT"

    filtered = client.get(
        "/inventory/movements",
        params={"movement_type": "IN"},
    )

    assert filtered.status_code == 200
    assert len(filtered.json()) == 1

    assert (
        db_session.scalar(
            select(Inventory).where(Inventory.variant_id == variant_id)
        ).quantity_on_hand
        == 8
    )


def test_inventory_rejects_insufficient_stock(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token, _ = login_test_user(client, db_session)
    variant_id, _ = create_test_variants(client, csrf_token)

    response = register_movement(
        client,
        csrf_token,
        variant_id,
        "OUT",
        5,
    )

    assert response.status_code == 409
    assert "insuficiente" in response.json()["detail"].lower()

    inventory = client.get("/inventory").json()[0]

    assert inventory["quantity_on_hand"] == 0

    history = client.get("/inventory/movements")

    assert history.status_code == 200
    assert history.json() == []


def test_supplier_direct_variant_rejects_stock_movement(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token, _ = login_test_user(client, db_session)
    _, supplier_variant_id = create_test_variants(client, csrf_token)

    response = register_movement(
        client,
        csrf_token,
        supplier_variant_id,
        "IN",
        10,
    )

    assert response.status_code == 409
    assert "fornecedor" in response.json()["detail"].lower()


def test_inventory_minimum_and_low_stock_filter(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token, _ = login_test_user(client, db_session)
    variant_id, _ = create_test_variants(client, csrf_token)

    register_movement(
        client,
        csrf_token,
        variant_id,
        "IN",
        5,
    )

    response = client.patch(
        f"/inventory/{variant_id}/minimum",
        headers={"X-CSRF-Token": csrf_token},
        json={"minimum_quantity": 8},
    )

    assert response.status_code == 200
    assert response.json()["minimum_quantity"] == 8

    low_stock = client.get(
        "/inventory",
        params={"low_stock": "true"},
    )

    assert low_stock.status_code == 200
    assert len(low_stock.json()) == 1

    normal_stock = client.get(
        "/inventory",
        params={"low_stock": "false"},
    )

    assert normal_stock.status_code == 200
    assert normal_stock.json() == []

    summary = client.get("/inventory/summary").json()

    assert summary["low_stock_variants"] == 1
    assert summary["out_of_stock_variants"] == 0


def test_inventory_rejects_invalid_payloads(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token, _ = login_test_user(client, db_session)
    variant_id, _ = create_test_variants(client, csrf_token)

    invalid_quantity = register_movement(
        client,
        csrf_token,
        variant_id,
        "IN",
        0,
    )

    assert invalid_quantity.status_code == 422

    missing_adjustment_reason = register_movement(
        client,
        csrf_token,
        variant_id,
        "ADJUSTMENT_IN",
        5,
    )

    assert missing_adjustment_reason.status_code == 422

    invalid_reference = client.post(
        f"/inventory/{variant_id}/movements",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "movement_type": "IN",
            "quantity": 5,
            "reference_type": "ORDER",
        },
    )

    assert invalid_reference.status_code == 422

    invalid_minimum = client.patch(
        f"/inventory/{variant_id}/minimum",
        headers={"X-CSRF-Token": csrf_token},
        json={"minimum_quantity": -1},
    )

    assert invalid_minimum.status_code == 422


def test_inventory_returns_not_found_for_unknown_variant(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token, _ = login_test_user(client, db_session)

    response = register_movement(
        client,
        csrf_token,
        999999,
        "IN",
        5,
    )

    assert response.status_code == 404
