import csv
import io
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password
from app.modules.inventory.models import Inventory
from app.modules.orders.models import Order, OrderItem
from app.modules.products.models import Product, ProductVariant

TEST_PASSWORD = "Test-password-2026!"


def authenticate_report_user(
    client: TestClient,
    db_session: Session,
    is_superuser: bool,
) -> None:
    email = "reports-admin@example.com" if is_superuser else "reports-user@example.com"

    user = User(
        name="Usuário de Relatórios",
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


def create_report_data(db_session: Session) -> None:
    product = Product(
        name="Tênis de Relatório",
        base_price=Decimal("100.00"),
        is_active=True,
    )
    db_session.add(product)
    db_session.flush()

    variant = ProductVariant(
        product_id=product.id,
        sku="KHD-REPORT-001",
        size="42",
        color="Preto",
        price=Decimal("100.00"),
        cost_price=Decimal("40.00"),
        fulfillment_mode="OWN_STOCK",
        is_active=True,
    )
    db_session.add(variant)
    db_session.flush()

    db_session.add(
        Inventory(
            variant_id=variant.id,
            quantity_on_hand=8,
            quantity_reserved=2,
            minimum_quantity=5,
        )
    )

    order = Order(
        order_number="KHD-API-REPORT-001",
        status="DELIVERED",
        payment_status="PENDING",
        subtotal=Decimal("100.00"),
        discount_amount=Decimal("0.00"),
        shipping_amount=Decimal("10.00"),
        total_amount=Decimal("110.00"),
        currency="BRL",
        created_at=datetime(2026, 11, 5, 12, 0, tzinfo=UTC),
    )
    db_session.add(order)
    db_session.flush()

    db_session.add(
        OrderItem(
            order_id=order.id,
            variant_id=variant.id,
            fulfillment_mode_snapshot="OWN_STOCK",
            product_name_snapshot="Tênis de Relatório",
            sku_snapshot="KHD-REPORT-001",
            size_snapshot="42",
            color_snapshot="Preto",
            unit_price=Decimal("100.00"),
            unit_cost=Decimal("40.00"),
            quantity=1,
            subtotal=Decimal("100.00"),
        )
    )
    db_session.commit()


def test_report_routes_require_authentication(
    client: TestClient,
) -> None:
    responses = [
        client.get("/reports/summary"),
        client.get("/reports/top-products"),
        client.get("/reports/stock"),
        client.get("/reports/export?report_type=summary"),
    ]

    assert all(response.status_code == 401 for response in responses)


def test_report_routes_require_superuser(
    client: TestClient,
    db_session: Session,
) -> None:
    authenticate_report_user(client, db_session, is_superuser=False)

    responses = [
        client.get("/reports/summary"),
        client.get("/reports/top-products"),
        client.get("/reports/stock"),
        client.get("/reports/export?report_type=summary"),
    ]

    assert all(response.status_code == 403 for response in responses)


def test_admin_can_access_report_endpoints(
    client: TestClient,
    db_session: Session,
) -> None:
    authenticate_report_user(client, db_session, is_superuser=True)
    create_report_data(db_session)

    period = {
        "start_date": "2026-11-05",
        "end_date": "2026-11-05",
    }

    summary = client.get("/reports/summary", params=period)

    assert summary.status_code == 200, summary.json()

    summary_data = summary.json()

    assert summary_data["total_orders"] == 1
    assert summary_data["delivered_orders"] == 1
    assert summary_data["non_cancelled_order_value"] == "110.00"
    assert summary_data["non_cancelled_items"] == 1
    assert summary_data["average_order_value"] == "110.00"
    assert summary_data["inventory"]["total_variants"] == 1
    assert summary_data["inventory"]["total_quantity_available"] == 6

    top_products = client.get("/reports/top-products", params=period)

    assert top_products.status_code == 200, top_products.json()
    assert len(top_products.json()) == 1
    assert top_products.json()[0]["sku"] == "KHD-REPORT-001"
    assert top_products.json()[0]["total_quantity"] == 1

    stock = client.get("/reports/stock")

    assert stock.status_code == 200, stock.json()
    assert len(stock.json()) == 1
    assert stock.json()[0]["sku"] == "KHD-REPORT-001"
    assert stock.json()[0]["quantity_available"] == 6

    low_stock = client.get(
        "/reports/stock",
        params={"low_stock": "true"},
    )

    assert low_stock.status_code == 200
    assert low_stock.json() == []


@pytest.mark.parametrize(
    "endpoint",
    ["/reports/summary", "/reports/top-products"],
)
def test_report_endpoints_reject_invalid_period(
    client: TestClient,
    db_session: Session,
    endpoint: str,
) -> None:
    authenticate_report_user(client, db_session, is_superuser=True)

    response = client.get(
        endpoint,
        params={
            "start_date": "2026-11-06",
            "end_date": "2026-11-05",
        },
    )

    assert response.status_code == 422
    assert "data final não pode ser anterior" in response.json()["detail"]


def test_report_endpoints_validate_pagination_limits(
    client: TestClient,
    db_session: Session,
) -> None:
    authenticate_report_user(client, db_session, is_superuser=True)

    invalid_top_products = client.get(
        "/reports/top-products",
        params={"limit": 51},
    )
    invalid_stock = client.get(
        "/reports/stock",
        params={"limit": 101},
    )

    assert invalid_top_products.status_code == 422
    assert invalid_stock.status_code == 422


def test_report_export_generates_csv_for_all_report_types(
    client: TestClient,
    db_session: Session,
) -> None:
    authenticate_report_user(client, db_session, is_superuser=True)
    create_report_data(db_session)

    period = {
        "start_date": "2026-11-05",
        "end_date": "2026-11-05",
    }

    summary = client.get(
        "/reports/export",
        params={"report_type": "summary", **period},
    )

    assert summary.status_code == 200
    assert summary.headers["content-type"].startswith("text/csv")
    assert 'filename="khoda-resumo.csv"' in summary.headers["content-disposition"]
    assert summary.content.startswith(b"\xef\xbb\xbf")

    summary_rows = list(
        csv.reader(
            io.StringIO(summary.content.decode("utf-8-sig")),
            delimiter=";",
        )
    )
    summary_values = {row[0]: row[1] for row in summary_rows[1:]}

    assert summary_rows[0] == ["Indicador", "Valor"]
    assert summary_values["Total de pedidos"] == "1"
    assert summary_values["Valor dos pedidos não cancelados"] == "110.00"

    products = client.get(
        "/reports/export",
        params={"report_type": "top-products", **period},
    )

    assert products.status_code == 200
    assert (
        'filename="khoda-produtos-mais-vendidos.csv"'
        in (products.headers["content-disposition"])
    )

    product_rows = list(
        csv.reader(
            io.StringIO(products.content.decode("utf-8-sig")),
            delimiter=";",
        )
    )

    assert product_rows[0] == [
        "Produto",
        "SKU",
        "Quantidade vendida",
        "Valor dos itens",
    ]
    assert product_rows[1][0] == "Tênis de Relatório"
    assert product_rows[1][1] == "KHD-REPORT-001"
    assert product_rows[1][2] == "1"

    stock = client.get(
        "/reports/export",
        params={"report_type": "stock"},
    )

    assert stock.status_code == 200
    assert 'filename="khoda-estoque.csv"' in stock.headers["content-disposition"]

    stock_rows = list(
        csv.reader(
            io.StringIO(stock.content.decode("utf-8-sig")),
            delimiter=";",
        )
    )

    assert stock_rows[0] == [
        "Produto",
        "SKU",
        "Tamanho",
        "Cor",
        "Estoque físico",
        "Reservado",
        "Disponível",
        "Estoque mínimo",
        "Atualizado em",
    ]
    assert stock_rows[1][0] == "Tênis de Relatório"
    assert stock_rows[1][1] == "KHD-REPORT-001"
    assert stock_rows[1][6] == "6"


def test_stock_export_rejects_period_filters(
    client: TestClient,
    db_session: Session,
) -> None:
    authenticate_report_user(client, db_session, is_superuser=True)

    response = client.get(
        "/reports/export",
        params={
            "report_type": "stock",
            "start_date": "2026-11-01",
            "end_date": "2026-11-05",
        },
    )

    assert response.status_code == 422
    assert "posição atual" in response.json()["detail"]


def test_report_csv_escapes_formula_injection(
    client: TestClient,
    db_session: Session,
) -> None:
    authenticate_report_user(client, db_session, is_superuser=True)
    create_report_data(db_session)

    product = db_session.scalar(select(Product))
    assert product is not None

    product.name = '=HYPERLINK("https://example.com")'
    db_session.commit()

    stock_api = client.get("/reports/stock")
    assert stock_api.status_code == 200
    assert len(stock_api.json()) == 1, stock_api.json()

    response = client.get(
        "/reports/export",
        params={"report_type": "stock"},
    )

    assert response.status_code == 200

    rows = list(
        csv.reader(
            io.StringIO(response.content.decode("utf-8-sig")),
            delimiter=";",
        )
    )

    assert rows[1][0] == '\'=HYPERLINK("https://example.com")'
