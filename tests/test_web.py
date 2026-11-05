from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password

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
    assert 'id="logout-button"' in response.text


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
    assert "/static/js/products.js" in response.text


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
