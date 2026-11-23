from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password
from app.modules.inventory.models import Inventory
from app.modules.orders.models import Order
from app.modules.products.models import Product, ProductVariant
from app.modules.suppliers.models import Supplier

TEST_PASSWORD = "Test-password-2026!"


def create_test_user(db: Session) -> User:
    user = User(
        name="Administrador Khoda",
        email="khoda@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=True,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def test_login_page_loads(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Entrar | Khoda" in response.text
    assert 'id="login-form"' in response.text
    assert "/static/css/app.css" in response.text
    assert "/static/js/login.js" in response.text


def test_static_files_are_available(client: TestClient) -> None:
    assets = [
        "/static/css/app.css",
        "/static/js/login.js",
        "/static/js/dashboard.js",
        "/static/js/suppliers.js",
        "/static/js/products.js",
        "/static/js/categories.js",
        "/static/js/brands.js",
        "/static/js/assistant.js",
        "/static/img/khoda-bear.svg",
    ]

    for asset in assets:
        response = client.get(asset)
        assert response.status_code == 200, asset


def test_dashboard_redirects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get("/dashboard", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_dashboard_loads_for_authenticated_user(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert "Painel | Khoda" in response.text
    assert "Administrador Khoda" in response.text
    assert "Visão geral" in response.text
    assert "Produtos cadastrados" in response.text
    assert 'href="/dashboard/products"' in response.text
    assert 'href="/dashboard/categories"' in response.text
    assert 'href="/dashboard/brands"' in response.text
    assert "Gerencie as marcas do catálogo" in response.text
    assert 'id="logout-button"' in response.text


def test_dashboard_summary_requires_authentication(
    client: TestClient,
) -> None:
    response = client.get("/dashboard/summary")

    assert response.status_code == 401
    assert response.json()["detail"] == "Autenticação necessária."


def test_dashboard_summary_returns_current_database_metrics(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    active_product = Product(
        name="Tênis Ativo",
        base_price=Decimal("199.90"),
        is_active=True,
    )
    inactive_product = Product(
        name="Tênis Inativo",
        base_price=Decimal("149.90"),
        is_active=False,
    )
    db_session.add_all([active_product, inactive_product])
    db_session.flush()

    variant = ProductVariant(
        product_id=active_product.id,
        sku="DASH-001",
        fulfillment_mode="OWN_STOCK",
    )
    db_session.add(variant)
    db_session.flush()

    inventory = Inventory(
        variant_id=variant.id,
        quantity_on_hand=12,
        quantity_reserved=3,
        minimum_quantity=2,
    )

    suppliers = [
        Supplier(name="Fornecedor Ativo", is_active=True),
        Supplier(name="Fornecedor Inativo", is_active=False),
    ]

    orders = [
        Order(
            order_number="DASH-ORDER-001",
            subtotal=Decimal("100.00"),
            total_amount=Decimal("100.00"),
            status="PENDING",
        ),
        Order(
            order_number="DASH-ORDER-002",
            subtotal=Decimal("150.00"),
            total_amount=Decimal("150.00"),
            status="CANCELLED",
        ),
    ]

    db_session.add_all([inventory, *suppliers, *orders])
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert login_response.status_code == 200

    first_response = client.get("/dashboard/summary")

    assert first_response.status_code == 200
    assert first_response.json() == {
        "products": 2,
        "orders": 2,
        "active_suppliers": 1,
        "available_stock": 9,
    }
    assert "no-store" in first_response.headers["cache-control"]

    db_session.add(
        Product(
            name="Novo Produto",
            base_price=Decimal("89.90"),
        )
    )
    db_session.add(Supplier(name="Novo Fornecedor", is_active=True))
    db_session.add(
        Order(
            order_number="DASH-ORDER-003",
            subtotal=Decimal("80.00"),
            total_amount=Decimal("80.00"),
        )
    )
    inventory.quantity_on_hand = 20
    db_session.commit()

    second_response = client.get("/dashboard/summary")

    assert second_response.status_code == 200
    assert second_response.json() == {
        "products": 3,
        "orders": 3,
        "active_suppliers": 2,
        "available_stock": 17,
    }

    dashboard_response = client.get("/dashboard")

    assert dashboard_response.status_code == 200
    assert '<strong id="metric-products">3</strong>' in dashboard_response.text
    assert '<strong id="metric-orders">3</strong>' in dashboard_response.text
    assert '<strong id="metric-active-suppliers">2</strong>' in dashboard_response.text
    assert '<strong id="metric-available-stock">17</strong>' in dashboard_response.text



def test_brands_page_redirects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get(
        "/dashboard/brands",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_brands_page_loads_for_authenticated_admin(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert login_response.status_code == 200

    response = client.get("/dashboard/brands")

    assert response.status_code == 200
    assert "Marcas | Khoda" in response.text
    assert "/static/js/brands.js" in response.text
    assert 'id="brand-list"' in response.text
    assert 'id="brand-form"' in response.text
    assert 'id="brand-confirmation"' in response.text
    assert 'href="/dashboard/brands" class="nav-link active"' in response.text
    assert 'id="logout-button"' in response.text


def test_brands_page_rejects_non_admin_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = User(
        name="Usuário Comum",
        email="brands-user@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )
    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "brands-user@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert login_response.status_code == 200

    response = client.get("/dashboard/brands")

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Acesso permitido somente a administradores."
    )


def test_suppliers_page_redirects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get(
        "/dashboard/suppliers",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_suppliers_page_loads_for_authenticated_user(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/suppliers")

    assert response.status_code == 200
    assert "Fornecedores | Khoda" in response.text
    assert "Novo fornecedor" in response.text
    assert "/static/js/suppliers.js" in response.text
    assert 'id="supplier-confirmation"' in response.text
    assert 'id="cancel-supplier-confirmation"' in response.text
    assert 'id="confirm-supplier-action"' in response.text


def test_suppliers_page_rejects_non_admin_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = User(
        name="Usuário Comum",
        email="user@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "user@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/suppliers")

    assert response.status_code == 403
    assert response.json()["detail"] == ("Acesso permitido somente a administradores.")


def test_products_page_redirects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get(
        "/dashboard/products",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_products_page_loads_for_authenticated_user(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/products")

    assert response.status_code == 200
    assert "Produtos | Khoda" in response.text
    assert 'id="new-product-button"' in response.text
    assert 'id="product-search"' in response.text
    assert 'id="product-list"' in response.text
    assert 'id="product-form"' in response.text
    assert 'id="product-brand-id"' in response.text
    assert 'id="legacy-brand-note"' in response.text
    assert 'id="product-brand"' not in response.text
    assert "/static/js/products.js" in response.text


def test_product_brand_loading_blocks_form_save() -> None:
    script_path = Path(__file__).parents[1] / "app" / "static" / "js" / "products.js"
    script = script_path.read_text()

    assert '"Carregando marcas..."' in script
    assert '"Marcas indisponíveis"' in script
    assert "if (!brandsLoaded) {" in script
    assert "As marcas ainda estão sendo carregadas. Aguarde para salvar." in script
    assert "showBrandLoadingMessage();" in script
    assert "showBrandLoadError();" in script
    assert "saveButton.disabled = !brandsLoaded;" in script


def test_products_page_rejects_non_admin_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = User(
        name="Usuário Comum",
        email="user@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "user@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/products")

    assert response.status_code == 403
    assert response.json()["detail"] == ("Acesso permitido somente a administradores.")


def test_categories_page_redirects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get(
        "/dashboard/categories",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_categories_page_loads_for_authenticated_user(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/categories")

    assert response.status_code == 200
    assert "Categorias | Khoda" in response.text
    assert 'id="new-category-button"' in response.text
    assert 'id="category-search"' in response.text
    assert 'id="category-list"' in response.text
    assert 'id="category-form"' in response.text
    assert 'id="category-parent"' in response.text
    assert "/static/js/categories.js" in response.text


def test_categories_page_rejects_non_admin_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = User(
        name="Usuário Comum",
        email="user@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "user@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/categories")

    assert response.status_code == 403
    assert response.json()["detail"] == ("Acesso permitido somente a administradores.")


def test_category_and_supplier_scripts_support_deletion(
    client: TestClient,
) -> None:
    for filename in ("categories.js", "suppliers.js"):
        response = client.get(f"/static/js/{filename}")

        assert response.status_code == 200
        assert "createActionButton(" in response.text
        assert '"Excluir"' in response.text
        assert 'method: "DELETE"' in response.text
        assert "pending" in response.text

        if filename == "categories.js":
            assert "histórico de sincronização" in response.text
            assert "desative a categoria" in response.text


def test_assistant_page_redirects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get(
        "/dashboard/assistant",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_assistant_page_loads_for_authenticated_user(
    client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "ai_provider", "ollama")
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/assistant")

    assert response.status_code == 200
    assert "Assistente Khoda | Khoda" in response.text
    assert "IA configurada" in response.text
    assert "Ollama" in response.text
    assert "IA não conectada" not in response.text
    assert "As respostas de IA ainda não estão disponíveis." not in response.text
    assert 'id="assistant-message-form"' in response.text
    assert 'id="conversation-list"' in response.text
    assert 'id="assistant-messages"' in response.text
    assert "/static/js/assistant.js" in response.text


def test_assistant_page_rejects_non_admin_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = User(
        name="Usuário Comum",
        email="assistant-user@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "assistant-user@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/assistant")

    assert response.status_code == 403
    assert response.json()["detail"] == ("Acesso permitido somente a administradores.")


def test_inventory_page_redirects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get(
        "/dashboard/inventory",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_inventory_page_loads_for_authenticated_user(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/inventory")

    assert response.status_code == 200
    assert "Estoque | Khoda" in response.text
    assert 'id="inventory-list"' in response.text
    assert 'id="movement-form"' in response.text
    assert 'id="minimum-form"' in response.text
    assert 'id="movement-list"' in response.text
    assert "/static/js/inventory.js" in response.text


def test_inventory_page_rejects_non_admin_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = User(
        name="Usuário Comum",
        email="inventory-user@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "inventory-user@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/inventory")

    assert response.status_code == 403
    assert response.json()["detail"] == ("Acesso permitido somente a administradores.")


def test_inventory_static_script_is_available(
    client: TestClient,
) -> None:
    response = client.get("/static/js/inventory.js")

    assert response.status_code == 200
    assert "loadInventory" in response.text
    assert "/inventory/summary" in response.text
    assert "X-CSRF-Token" in response.text


def test_reports_page_redirects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get(
        "/dashboard/reports",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_reports_page_loads_for_authenticated_admin(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/reports")

    assert response.status_code == 200
    assert "Relatórios | Khoda" in response.text
    assert 'id="report-start-date"' in response.text
    assert 'id="report-total-orders"' in response.text
    assert 'id="report-top-products"' in response.text
    assert 'id="report-stock-list"' in response.text
    assert 'id="export-summary"' in response.text
    assert "/static/js/reports.js" in response.text


def test_reports_page_rejects_non_admin_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = User(
        name="Usuário Comum",
        email="reports-user@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "reports-user@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/reports")

    assert response.status_code == 403
    assert response.json()["detail"] == ("Acesso permitido somente a administradores.")


def test_reports_static_script_is_available(
    client: TestClient,
) -> None:
    response = client.get("/static/js/reports.js")

    assert response.status_code == 200
    assert "/reports/summary" in response.text
    assert "/reports/top-products" in response.text
    assert "/reports/stock" in response.text
    assert "/reports/export" in response.text


def test_orders_page_loads_for_authenticated_admin(
    client: TestClient,
    db_session: Session,
) -> None:
    create_test_user(db_session)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "khoda@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    response = client.get("/dashboard/orders")

    assert response.status_code == 200
    assert "Pedidos | Khoda" in response.text
    assert 'id="orders-list"' in response.text
    assert 'id="orders-status-filter"' in response.text
    assert 'id="order-details-panel"' in response.text
    assert "/static/js/orders.js" in response.text


def test_orders_page_rejects_unauthenticated_user(
    client: TestClient,
) -> None:
    response = client.get(
        "/dashboard/orders",
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_orders_page_rejects_non_admin_user(
    client: TestClient,
    db_session: Session,
) -> None:
    user = User(
        name="Usuário Comum",
        email="orders-page-user@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )
    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": "orders-page-user@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert login_response.status_code == 200

    response = client.get("/dashboard/orders")
    assert response.status_code == 403
