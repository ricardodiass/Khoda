from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password
from app.modules.customers.models import Customer
from app.modules.inventory.models import (
    Inventory,
    InventoryMovement,
    InventoryReservation,
)
from app.modules.orders.expiration import (
    OrderReservationExpirationError,
    expire_pending_order_reservations,
)
from app.modules.orders.expiration_cli import run_expiration_batches
from app.modules.orders.models import Order, OrderStatusHistory
from app.modules.products.models import Product, ProductVariant
from app.modules.suppliers.models import Supplier, SupplierVariant

TEST_PASSWORD = "Test-password-2026!"


def authenticate_order_user(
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
def order_admin_client(
    client: TestClient,
    db_session: Session,
) -> tuple[TestClient, str]:
    csrf_token = authenticate_order_user(
        client,
        db_session,
        "orders-admin@example.com",
        True,
    )

    return client, csrf_token


@pytest.fixture
def order_regular_client(
    client: TestClient,
    db_session: Session,
) -> tuple[TestClient, str]:
    csrf_token = authenticate_order_user(
        client,
        db_session,
        "orders-user@example.com",
        False,
    )

    return client, csrf_token


def create_stock_variant(
    db_session: Session,
    quantity: int = 10,
) -> ProductVariant:
    product = Product(
        name="Camiseta de Teste",
        base_price=Decimal("99.90"),
        is_active=True,
    )
    db_session.add(product)
    db_session.flush()

    variant = ProductVariant(
        product_id=product.id,
        sku="KHD-ORDER-001",
        size="M",
        color="Preto",
        price=Decimal("99.90"),
        cost_price=Decimal("45.00"),
        fulfillment_mode="OWN_STOCK",
        is_active=True,
    )
    db_session.add(variant)
    db_session.flush()

    db_session.add(
        Inventory(
            variant_id=variant.id,
            quantity_on_hand=quantity,
            quantity_reserved=0,
            minimum_quantity=2,
        )
    )
    db_session.commit()

    return variant


def create_order(
    client: TestClient,
    csrf_token: str,
    variant_id: int,
    quantity: int = 1,
    extra_data: dict | None = None,
):
    payload = {
        "items": [
            {
                "variant_id": variant_id,
                "quantity": quantity,
            }
        ],
    }

    if extra_data:
        payload.update(extra_data)

    return client.post(
        "/orders",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )


def test_order_routes_require_authentication(
    client: TestClient,
) -> None:
    responses = [
        client.get("/orders"),
        client.get("/orders/1"),
        client.post(
            "/orders",
            json={"items": [{"variant_id": 1, "quantity": 1}]},
        ),
    ]

    assert all(response.status_code == 401 for response in responses)


def test_order_routes_require_superuser(
    order_regular_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = order_regular_client
    headers = {"X-CSRF-Token": csrf_token}

    responses = [
        client.get("/orders"),
        client.get("/orders/1"),
        client.post(
            "/orders",
            json={"items": [{"variant_id": 1, "quantity": 1}]},
            headers=headers,
        ),
    ]

    assert all(response.status_code == 403 for response in responses)


def test_create_order_requires_csrf(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, _ = order_admin_client
    variant = create_stock_variant(db_session)

    response = client.post(
        "/orders",
        json={"items": [{"variant_id": variant.id, "quantity": 1}]},
    )

    assert response.status_code == 403


def test_create_order_reserves_stock_and_calculates_total(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)

    response = create_order(
        client,
        csrf_token,
        variant.id,
        quantity=2,
        extra_data={
            "discount_amount": "10.00",
            "shipping_amount": "5.00",
            "notes": "Pedido de teste",
        },
    )

    assert response.status_code == 201, response.json()

    data = response.json()

    assert data["status"] == "PENDING"
    assert data["payment_status"] == "PENDING"
    assert data["subtotal"] == "199.80"
    assert data["discount_amount"] == "10.00"
    assert data["shipping_amount"] == "5.00"
    assert data["total_amount"] == "194.80"
    assert data["currency"] == "BRL"
    assert data["notes"] == "Pedido de teste"
    assert len(data["items"]) == 1
    assert data["items"][0]["quantity"] == 2
    assert data["items"][0]["unit_price"] == "99.90"
    assert data["items"][0]["unit_cost"] == "45.00"
    assert data["items"][0]["product_name_snapshot"] == "Camiseta de Teste"
    assert data["items"][0]["sku_snapshot"] == "KHD-ORDER-001"
    assert len(data["status_history"]) == 1
    assert data["status_history"][0]["new_status"] == "PENDING"

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == data["id"])
    )

    assert inventory.quantity_on_hand == 5
    assert inventory.quantity_reserved == 2
    assert inventory.quantity_available == 3
    assert reservation is not None
    assert reservation.quantity == 2
    assert reservation.status == "ACTIVE"


def test_create_order_rejects_insufficient_stock(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=2)

    response = create_order(
        client,
        csrf_token,
        variant.id,
        quantity=3,
    )

    assert response.status_code == 409
    assert "Estoque insuficiente" in response.json()["detail"]

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )

    assert inventory.quantity_on_hand == 2
    assert inventory.quantity_reserved == 0
    assert db_session.scalar(select(Order)) is None


def test_get_order_returns_not_found(
    order_admin_client: tuple[TestClient, str],
) -> None:
    client, _ = order_admin_client

    response = client.get("/orders/999")

    assert response.status_code == 404


def test_create_order_rejects_duplicate_variants(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    response = client.post(
        "/orders",
        json={
            "items": [
                {"variant_id": variant.id, "quantity": 1},
                {"variant_id": variant.id, "quantity": 2},
            ],
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 409
    assert "Não repita a mesma variante" in response.json()["detail"]


def test_update_order_status_requires_authentication(
    client: TestClient,
) -> None:
    response = client.patch(
        "/orders/1/status",
        json={"status": "CONFIRMED"},
    )

    assert response.status_code == 401


def test_update_order_status_requires_superuser(
    order_regular_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = order_regular_client

    response = client.patch(
        "/orders/1/status",
        json={"status": "CONFIRMED"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 403


def test_update_order_status_requires_csrf(
    order_admin_client: tuple[TestClient, str],
) -> None:
    client, _ = order_admin_client

    response = client.patch(
        "/orders/1/status",
        json={"status": "CONFIRMED"},
    )

    assert response.status_code == 403


def test_update_order_status_returns_not_found(
    order_admin_client: tuple[TestClient, str],
) -> None:
    client, csrf_token = order_admin_client

    response = client.patch(
        "/orders/999/status",
        json={"status": "CONFIRMED"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 404


def change_order_status(
    client: TestClient,
    csrf_token: str,
    order_id: int,
    new_status: str,
    reason: str | None = None,
):
    payload = {"status": new_status}

    if reason is not None:
        payload["reason"] = reason

    return client.patch(
        f"/orders/{order_id}/status",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )


def test_cancel_order_releases_stock_reservation(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)

    creation = create_order(
        client,
        csrf_token,
        variant.id,
        quantity=2,
    )
    assert creation.status_code == 201, creation.json()
    order_id = creation.json()["id"]

    response = change_order_status(
        client,
        csrf_token,
        order_id,
        "CANCELLED",
        "Cancelamento solicitado.",
    )

    assert response.status_code == 200, response.json()
    data = response.json()

    assert data["status"] == "CANCELLED"

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    movements = db_session.scalars(
        select(InventoryMovement).where(
            InventoryMovement.reference_type == "ORDER",
            InventoryMovement.reference_id == order_id,
        )
    ).all()

    assert inventory.quantity_on_hand == 5
    assert inventory.quantity_reserved == 0
    assert inventory.quantity_available == 5
    assert reservation.status == "RELEASED"
    assert movements == []

    cancellation_history = next(
        entry for entry in data["status_history"] if entry["new_status"] == "CANCELLED"
    )
    assert cancellation_history["previous_status"] == "PENDING"
    assert cancellation_history["reason"] == "Cancelamento solicitado."


def test_ship_order_consumes_reservation_and_registers_movement(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)

    creation = create_order(
        client,
        csrf_token,
        variant.id,
        quantity=2,
    )
    assert creation.status_code == 201, creation.json()
    order_id = creation.json()["id"]

    for new_status in ("CONFIRMED", "PROCESSING", "SHIPPED"):
        response = change_order_status(
            client,
            csrf_token,
            order_id,
            new_status,
        )
        assert response.status_code == 200, response.json()
        assert response.json()["status"] == new_status

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    movement = db_session.scalar(
        select(InventoryMovement).where(
            InventoryMovement.reference_type == "ORDER",
            InventoryMovement.reference_id == order_id,
        )
    )

    assert inventory.quantity_on_hand == 3
    assert inventory.quantity_reserved == 0
    assert inventory.quantity_available == 3
    assert reservation.status == "CONSUMED"
    assert movement is not None
    assert movement.variant_id == variant.id
    assert movement.movement_type == "OUT"
    assert movement.quantity == 2
    assert movement.created_by_user_id is not None
    assert movement.reason == f"Envio do pedido {creation.json()['order_number']}."


def test_order_cannot_skip_status_transitions(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)

    creation = create_order(
        client,
        csrf_token,
        variant.id,
        quantity=2,
    )
    assert creation.status_code == 201, creation.json()
    order_id = creation.json()["id"]

    response = change_order_status(
        client,
        csrf_token,
        order_id,
        "SHIPPED",
    )

    assert response.status_code == 409
    assert "Transição de status não permitida" in response.json()["detail"]

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    movements = db_session.scalars(
        select(InventoryMovement).where(
            InventoryMovement.reference_type == "ORDER",
            InventoryMovement.reference_id == order_id,
        )
    ).all()

    assert inventory.quantity_on_hand == 5
    assert inventory.quantity_reserved == 2
    assert reservation.status == "ACTIVE"
    assert movements == []


def test_supplier_direct_order_does_not_reserve_or_consume_own_stock(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client

    product = Product(
        name="Tênis de Fornecedor",
        base_price=Decimal("299.90"),
        is_active=True,
    )
    db_session.add(product)
    db_session.flush()

    variant = ProductVariant(
        product_id=product.id,
        sku="KHD-SUPPLIER-001",
        size="42",
        color="Branco",
        price=Decimal("299.90"),
        cost_price=None,
        fulfillment_mode="SUPPLIER_DIRECT",
        is_active=True,
    )
    supplier = Supplier(
        name="Fornecedor Direto",
        is_active=True,
    )
    db_session.add_all([variant, supplier])
    db_session.flush()

    db_session.add(
        SupplierVariant(
            supplier_id=supplier.id,
            variant_id=variant.id,
            cost_price=Decimal("150.00"),
            lead_time_days=5,
            is_preferred=True,
            is_active=True,
        )
    )
    db_session.commit()

    response = create_order(
        client,
        csrf_token,
        variant.id,
        quantity=2,
    )

    assert response.status_code == 201, response.json()

    data = response.json()
    order_id = data["id"]

    assert data["items"][0]["fulfillment_mode_snapshot"] == "SUPPLIER_DIRECT"
    assert data["items"][0]["unit_cost"] == "150.00"

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )

    assert inventory is None
    assert reservation is None

    for status in ("CONFIRMED", "PROCESSING", "SHIPPED"):
        response = change_order_status(
            client,
            csrf_token,
            order_id,
            status,
        )
        assert response.status_code == 200, response.json()

    movements = db_session.scalars(
        select(InventoryMovement).where(
            InventoryMovement.reference_id == order_id,
            InventoryMovement.reference_type == "ORDER",
        )
    ).all()

    assert movements == []
    assert (
        db_session.scalar(select(Inventory).where(Inventory.variant_id == variant.id))
        is None
    )


def test_order_complete_status_lifecycle_records_history(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    created = create_order(client, csrf_token, variant.id)
    assert created.status_code == 201, created.json()

    order_id = created.json()["id"]
    expected_transitions = [
        ("CONFIRMED", "PENDING", "Pedido confirmado"),
        ("PROCESSING", "CONFIRMED", "Separação iniciada"),
        ("SHIPPED", "PROCESSING", "Pedido enviado"),
        ("DELIVERED", "SHIPPED", "Pedido entregue"),
    ]

    for status, previous_status, reason in expected_transitions:
        response = change_order_status(
            client,
            csrf_token,
            order_id,
            status,
            reason,
        )

        assert response.status_code == 200, response.json()
        data = response.json()

        assert data["status"] == status
        history_entry = data["status_history"][-1]
        assert history_entry["previous_status"] == previous_status
        assert history_entry["new_status"] == status
        assert history_entry["reason"] == reason
        assert history_entry["changed_by_user_id"] == data["created_by_user_id"]

    assert len(data["status_history"]) == 5


@pytest.mark.parametrize(
    "intermediate_status",
    ["CONFIRMED", "PROCESSING"],
)
def test_cancel_order_releases_reservation_from_intermediate_status(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
    intermediate_status: str,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)

    created = create_order(
        client,
        csrf_token,
        variant.id,
        quantity=2,
    )
    assert created.status_code == 201, created.json()

    order_id = created.json()["id"]

    for status in ("CONFIRMED", "PROCESSING"):
        if status == "PROCESSING" and intermediate_status == "CONFIRMED":
            break

        response = change_order_status(
            client,
            csrf_token,
            order_id,
            status,
        )
        assert response.status_code == 200, response.json()

    response = change_order_status(
        client,
        csrf_token,
        order_id,
        "CANCELLED",
        "Cancelamento solicitado",
    )

    assert response.status_code == 200, response.json()
    assert response.json()["status"] == "CANCELLED"

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )

    assert inventory.quantity_on_hand == 5
    assert inventory.quantity_reserved == 0
    assert reservation.status == "RELEASED"


@pytest.mark.parametrize(
    ("final_status", "transitions", "attempted_status"),
    [
        ("CANCELLED", [], "CONFIRMED"),
        (
            "DELIVERED",
            ["CONFIRMED", "PROCESSING", "SHIPPED"],
            "PROCESSING",
        ),
    ],
)
def test_terminal_order_status_cannot_be_changed(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
    final_status: str,
    transitions: list[str],
    attempted_status: str,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    created = create_order(client, csrf_token, variant.id)
    assert created.status_code == 201, created.json()

    order_id = created.json()["id"]

    for status in [*transitions, final_status]:
        response = change_order_status(
            client,
            csrf_token,
            order_id,
            status,
        )
        assert response.status_code == 200, response.json()

    history_before = response.json()["status_history"]

    response = change_order_status(
        client,
        csrf_token,
        order_id,
        attempted_status,
    )

    assert response.status_code == 409
    assert response.json()["detail"].startswith("Transição de status não permitida:")

    unchanged_order = client.get(f"/orders/{order_id}")
    assert unchanged_order.status_code == 200
    assert unchanged_order.json()["status"] == final_status
    assert unchanged_order.json()["status_history"] == history_before


def test_list_orders_filters_by_status(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=10)

    pending = create_order(client, csrf_token, variant.id)
    confirmed = create_order(client, csrf_token, variant.id)

    assert pending.status_code == 201, pending.json()
    assert confirmed.status_code == 201, confirmed.json()

    response = change_order_status(
        client,
        csrf_token,
        confirmed.json()["id"],
        "CONFIRMED",
    )
    assert response.status_code == 200, response.json()

    response = client.get("/orders?status=CONFIRMED")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == confirmed.json()["id"]


def test_list_orders_filters_by_customer(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=10)

    first_customer = client.post(
        "/customers",
        json={"name": "Primeiro Cliente"},
        headers={"X-CSRF-Token": csrf_token},
    )
    second_customer = client.post(
        "/customers",
        json={"name": "Segundo Cliente"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert first_customer.status_code == 201, first_customer.json()
    assert second_customer.status_code == 201, second_customer.json()

    first_order = create_order(
        client,
        csrf_token,
        variant.id,
        extra_data={"customer_id": first_customer.json()["id"]},
    )
    second_order = create_order(
        client,
        csrf_token,
        variant.id,
        extra_data={"customer_id": second_customer.json()["id"]},
    )

    assert first_order.status_code == 201, first_order.json()
    assert second_order.status_code == 201, second_order.json()

    response = client.get(f"/orders?customer_id={first_customer.json()['id']}")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == first_order.json()["id"]


def test_list_orders_supports_pagination_and_newest_first(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=10)

    created_orders = []

    for _ in range(3):
        response = create_order(client, csrf_token, variant.id)
        assert response.status_code == 201, response.json()
        created_orders.append(response.json()["id"])

    first_page = client.get("/orders?offset=0&limit=2")
    second_page = client.get("/orders?offset=2&limit=2")

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    first_page_ids = [order["id"] for order in first_page.json()]
    second_page_ids = [order["id"] for order in second_page.json()]

    expected_order = list(reversed(created_orders))

    assert first_page_ids == expected_order[:2]
    assert second_page_ids == expected_order[2:]
    assert set(first_page_ids).isdisjoint(second_page_ids)


def test_order_preserves_product_item_snapshots(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    created = create_order(client, csrf_token, variant.id)
    assert created.status_code == 201, created.json()

    order_id = created.json()["id"]

    product = db_session.get(Product, variant.product_id)
    assert product is not None

    product.name = "Camiseta Atualizada"
    variant.sku = "KHD-ORDER-UPDATED"
    variant.size = "G"
    variant.color = "Azul"
    variant.price = Decimal("149.90")
    variant.cost_price = Decimal("70.00")
    db_session.commit()

    response = client.get(f"/orders/{order_id}")

    assert response.status_code == 200

    item = response.json()["items"][0]

    assert item["product_name_snapshot"] == "Camiseta de Teste"
    assert item["sku_snapshot"] == "KHD-ORDER-001"
    assert item["size_snapshot"] == "M"
    assert item["color_snapshot"] == "Preto"
    assert item["unit_price"] == "99.90"
    assert item["unit_cost"] == "45.00"
    assert item["subtotal"] == "99.90"


def test_create_order_stores_shipping_and_billing_address_snapshots(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    customer = client.post(
        "/customers",
        json={"name": "Cliente dos Endereços"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert customer.status_code == 201, customer.json()

    response = create_order(
        client,
        csrf_token,
        variant.id,
        extra_data={
            "customer_id": customer.json()["id"],
            "addresses": [
                {
                    "address_type": "SHIPPING",
                    "recipient_name": "  Cliente Exemplo  ",
                    "postal_code": "70000-000",
                    "street": " Rua A ",
                    "number": " 10 ",
                    "complement": " Apto 2 ",
                    "neighborhood": " Asa Norte ",
                    "city": " Brasília ",
                    "state": " df ",
                },
                {
                    "address_type": "BILLING",
                    "recipient_name": "Financeiro",
                    "postal_code": "70000-001",
                    "street": "Rua B",
                    "number": "20",
                    "neighborhood": "Asa Sul",
                    "city": "Brasília",
                    "state": "DF",
                    "country": "BR",
                },
            ],
        },
    )

    assert response.status_code == 201, response.json()

    data = response.json()

    assert data["customer_id"] == customer.json()["id"]
    assert len(data["addresses"]) == 2

    addresses = {address["address_type"]: address for address in data["addresses"]}

    shipping = addresses["SHIPPING"]
    assert shipping["recipient_name"] == "Cliente Exemplo"
    assert shipping["postal_code"] == "70000-000"
    assert shipping["street"] == "Rua A"
    assert shipping["number"] == "10"
    assert shipping["complement"] == "Apto 2"
    assert shipping["neighborhood"] == "Asa Norte"
    assert shipping["city"] == "Brasília"
    assert shipping["state"] == "DF"
    assert shipping["country"] == "BR"

    billing = addresses["BILLING"]
    assert billing["recipient_name"] == "Financeiro"
    assert billing["street"] == "Rua B"
    assert billing["number"] == "20"
    assert billing["state"] == "DF"


@pytest.mark.parametrize("customer_state", ["missing", "inactive"])
def test_create_order_rejects_missing_or_inactive_customer(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
    customer_state: str,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    if customer_state == "inactive":
        customer = Customer(
            name="Cliente Inativo",
            is_active=False,
        )
        db_session.add(customer)
        db_session.commit()
        customer_id = customer.id
    else:
        customer_id = 999999999

    response = create_order(
        client,
        csrf_token,
        variant.id,
        extra_data={"customer_id": customer_id},
    )

    assert response.status_code == 409
    assert "Cliente não encontrado ou inativo" in response.json()["detail"]
    assert db_session.scalar(select(Order)) is None

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    assert inventory.quantity_reserved == 0


def test_create_order_rejects_discount_greater_than_subtotal(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    response = create_order(
        client,
        csrf_token,
        variant.id,
        extra_data={"discount_amount": "100.00"},
    )

    assert response.status_code == 409
    assert "desconto não pode ser maior que o subtotal" in response.json()["detail"]

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    assert inventory.quantity_reserved == 0
    assert db_session.scalar(select(Order)) is None


@pytest.mark.parametrize("inactive_target", ["product", "variant"])
def test_create_order_rejects_inactive_product_or_variant(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
    inactive_target: str,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    if inactive_target == "product":
        product = db_session.get(Product, variant.product_id)
        assert product is not None
        product.is_active = False
    else:
        variant.is_active = False

    db_session.commit()

    response = create_order(client, csrf_token, variant.id)

    assert response.status_code == 409
    assert "está inativo" in response.json()["detail"]
    assert db_session.scalar(select(Order)) is None

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    assert inventory.quantity_reserved == 0


def test_create_order_rejects_variant_without_inventory_record(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session)

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    assert inventory is not None

    db_session.delete(inventory)
    db_session.commit()

    response = create_order(client, csrf_token, variant.id)

    assert response.status_code == 409
    assert "Registro de estoque não encontrado" in response.json()["detail"]
    assert db_session.scalar(select(Order)) is None


def test_expire_pending_unpaid_order_releases_reservation(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)
    created = create_order(client, csrf_token, variant.id, quantity=2)
    assert created.status_code == 201

    order_id = created.json()["id"]
    now = datetime.now(UTC)

    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    reservation.expires_at = now - timedelta(minutes=1)
    db_session.flush()

    result = expire_pending_order_reservations(db_session, now=now)

    order = db_session.get(Order, order_id)
    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    history = db_session.scalar(
        select(OrderStatusHistory).where(
            OrderStatusHistory.order_id == order_id,
            OrderStatusHistory.new_status == "CANCELLED",
        )
    )

    assert result.orders_cancelled == 1
    assert result.reservations_expired == 1
    assert order.status == "CANCELLED"
    assert order.payment_status == "PENDING"
    assert reservation.status == "EXPIRED"
    assert inventory.quantity_on_hand == 5
    assert inventory.quantity_reserved == 0
    assert history is not None
    assert history.previous_status == "PENDING"
    assert history.changed_by_user_id is None
    assert history.reason


def test_expiration_ignores_reservation_not_yet_expired(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)
    created = create_order(client, csrf_token, variant.id, quantity=2)
    order_id = created.json()["id"]
    now = datetime.now(UTC)

    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    reservation.expires_at = now + timedelta(hours=1)
    db_session.flush()

    result = expire_pending_order_reservations(db_session, now=now)

    assert result.orders_cancelled == 0
    assert result.reservations_expired == 0
    assert db_session.get(Order, order_id).status == "PENDING"
    assert reservation.status == "ACTIVE"


def test_expiration_does_not_cancel_paid_order(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)
    created = create_order(client, csrf_token, variant.id, quantity=2)
    order_id = created.json()["id"]
    now = datetime.now(UTC)

    order = db_session.get(Order, order_id)
    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    order.payment_status = "PAID"
    reservation.expires_at = now - timedelta(minutes=1)
    db_session.flush()

    result = expire_pending_order_reservations(db_session, now=now)

    assert result.orders_cancelled == 0
    assert result.reservations_expired == 0
    assert order.status == "PENDING"
    assert reservation.status == "ACTIVE"


def test_expiration_rejects_inconsistent_reserved_quantity(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)
    created = create_order(client, csrf_token, variant.id, quantity=2)
    order_id = created.json()["id"]
    now = datetime.now(UTC)

    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )

    reservation.expires_at = now - timedelta(minutes=1)
    inventory.quantity_reserved = 1
    db_session.flush()

    with pytest.raises(OrderReservationExpirationError):
        expire_pending_order_reservations(db_session, now=now)

    assert db_session.get(Order, order_id).status == "PENDING"
    assert reservation.status == "ACTIVE"
    assert inventory.quantity_reserved == 1


def test_expiration_waits_until_all_order_reservations_expire(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    first_variant = create_stock_variant(db_session, quantity=5)

    second_product = Product(
        name="Segunda Camiseta",
        base_price=Decimal("99.90"),
        is_active=True,
    )
    db_session.add(second_product)
    db_session.flush()

    second_variant = ProductVariant(
        product_id=second_product.id,
        sku="KHD-ORDER-002",
        size="M",
        color="Azul",
        price=Decimal("99.90"),
        cost_price=Decimal("45.00"),
        fulfillment_mode="OWN_STOCK",
        is_active=True,
    )
    db_session.add(second_variant)
    db_session.flush()
    db_session.add(
        Inventory(
            variant_id=second_variant.id,
            quantity_on_hand=5,
            quantity_reserved=0,
            minimum_quantity=2,
        )
    )
    db_session.commit()

    created = create_order(
        client,
        csrf_token,
        first_variant.id,
        extra_data={
            "items": [
                {"variant_id": first_variant.id, "quantity": 2},
                {"variant_id": second_variant.id, "quantity": 1},
            ]
        },
    )
    assert created.status_code == 201, created.json()

    order_id = created.json()["id"]
    now = datetime.now(UTC)

    reservations = list(
        db_session.scalars(
            select(InventoryReservation)
            .where(InventoryReservation.order_id == order_id)
            .order_by(InventoryReservation.variant_id)
        ).all()
    )
    assert len(reservations) == 2

    reservations[0].expires_at = now - timedelta(minutes=1)
    reservations[1].expires_at = now + timedelta(hours=1)
    db_session.flush()

    result = expire_pending_order_reservations(db_session, now=now)

    assert result.orders_cancelled == 0
    assert result.reservations_expired == 0
    assert db_session.get(Order, order_id).status == "PENDING"
    assert all(item.status == "ACTIVE" for item in reservations)

    reservations[1].expires_at = now - timedelta(minutes=1)
    db_session.flush()

    result = expire_pending_order_reservations(db_session, now=now)

    assert result.orders_cancelled == 1
    assert result.reservations_expired == 2
    assert db_session.get(Order, order_id).status == "CANCELLED"
    assert all(item.status == "EXPIRED" for item in reservations)

    first_inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == first_variant.id)
    )
    second_inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == second_variant.id)
    )

    assert first_inventory.quantity_reserved == 0
    assert second_inventory.quantity_reserved == 0
    assert first_inventory.quantity_on_hand == 5
    assert second_inventory.quantity_on_hand == 5


def test_expiration_processes_orders_in_batches_without_releasing_twice(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)
    now = datetime.now(UTC)
    order_ids = []

    for _ in range(2):
        created = create_order(client, csrf_token, variant.id, quantity=1)
        assert created.status_code == 201

        order_id = created.json()["id"]
        order_ids.append(order_id)

        reservation = db_session.scalar(
            select(InventoryReservation).where(
                InventoryReservation.order_id == order_id
            )
        )
        reservation.expires_at = now - timedelta(minutes=1)
        db_session.flush()

    first = expire_pending_order_reservations(db_session, now=now, batch_size=1)
    second = expire_pending_order_reservations(db_session, now=now, batch_size=1)
    third = expire_pending_order_reservations(db_session, now=now, batch_size=1)

    assert first.orders_cancelled == 1
    assert second.orders_cancelled == 1
    assert third.orders_cancelled == 0
    assert first.reservations_expired == 1
    assert second.reservations_expired == 1
    assert third.reservations_expired == 0

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    assert inventory.quantity_on_hand == 5
    assert inventory.quantity_reserved == 0

    for order_id in order_ids:
        assert db_session.get(Order, order_id).status == "CANCELLED"

        reservation = db_session.scalar(
            select(InventoryReservation).where(
                InventoryReservation.order_id == order_id
            )
        )
        assert reservation.status == "EXPIRED"

        history_count = len(
            db_session.scalars(
                select(OrderStatusHistory).where(
                    OrderStatusHistory.order_id == order_id,
                    OrderStatusHistory.new_status == "CANCELLED",
                )
            ).all()
        )
        assert history_count == 1


def test_expiration_respects_outer_transaction_rollback(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)
    created = create_order(client, csrf_token, variant.id, quantity=2)
    order_id = created.json()["id"]
    now = datetime.now(UTC)

    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    reservation.expires_at = now - timedelta(minutes=1)
    db_session.flush()

    result = expire_pending_order_reservations(db_session, now=now)
    assert result.orders_cancelled == 1

    db_session.rollback()

    order = db_session.get(Order, order_id)
    reservation = db_session.scalar(
        select(InventoryReservation).where(InventoryReservation.order_id == order_id)
    )
    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )

    assert order.status == "PENDING"
    assert reservation.status == "ACTIVE"
    assert inventory.quantity_reserved == 2
    assert inventory.quantity_on_hand == 5


def test_expiration_cli_commits_batches_and_stops_when_empty(
    order_admin_client: tuple[TestClient, str],
    db_session: Session,
) -> None:
    client, csrf_token = order_admin_client
    variant = create_stock_variant(db_session, quantity=5)
    now = datetime.now(UTC)
    order_ids = []

    for _ in range(2):
        created = create_order(client, csrf_token, variant.id, quantity=1)
        assert created.status_code == 201
        order_ids.append(created.json()["id"])

        reservation = db_session.scalar(
            select(InventoryReservation).where(
                InventoryReservation.order_id == order_ids[-1]
            )
        )
        reservation.expires_at = now - timedelta(minutes=1)

    db_session.commit()

    session_factory = sessionmaker(
        bind=db_session.get_bind(),
        autoflush=False,
        expire_on_commit=False,
    )

    result = run_expiration_batches(session_factory, batch_size=1)

    db_session.expire_all()

    assert result.orders_cancelled == 2
    assert result.reservations_expired == 2

    for order_id in order_ids:
        assert db_session.get(Order, order_id).status == "CANCELLED"

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )
    assert inventory.quantity_reserved == 0
    assert inventory.quantity_on_hand == 5

    second_run = run_expiration_batches(session_factory, batch_size=1)

    assert second_run.orders_cancelled == 0
    assert second_run.reservations_expired == 0
