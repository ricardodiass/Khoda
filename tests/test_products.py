from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password
from app.modules.brands.models import Brand
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.inventory.models import Inventory
from app.modules.products.models import Product, ProductVariant

TEST_PASSWORD = "Test-password-2026!"


def create_test_user(
    db: Session,
    is_superuser: bool = True,
) -> User:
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

    return user


def login_test_user(
    client: TestClient,
    db: Session,
    is_superuser: bool = True,
) -> str:
    create_test_user(db, is_superuser)

    response = client.post(
        "/auth/login",
        json={
            "email": "admin@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200
    return response.json()["csrf_token"]


def product_payload() -> dict:
    return {
        "name": "Camiseta Khoda",
        "description": "Camiseta de demonstração.",
        "brand": "Khoda",
        "base_price": "99.90",
        "variants": [
            {
                "sku": "KHD-CAM-001",
                "size": "M",
                "color": "Preto",
                "price": "99.90",
                "cost_price": "45.00",
                "fulfillment_mode": "OWN_STOCK",
            },
            {
                "sku": "KHD-CAM-002",
                "size": "G",
                "color": "Roxo",
                "price": "109.90",
                "cost_price": "50.00",
                "fulfillment_mode": "SUPPLIER_DIRECT",
            },
        ],
    }


def test_products_require_authentication(client: TestClient) -> None:
    response = client.get("/products")

    assert response.status_code == 401


def test_products_require_superuser(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_user(client, db_session, is_superuser=False)

    response = client.get("/products")

    assert response.status_code == 403


def test_product_creation_requires_csrf(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_user(client, db_session)

    response = client.post(
        "/products",
        json=product_payload(),
    )

    assert response.status_code == 403


def test_create_product_creates_stock_only_for_own_stock(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_test_user(client, db_session)

    response = client.post(
        "/products",
        json=product_payload(),
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == "Camiseta Khoda"
    assert len(data["variants"]) == 2

    variants = {variant["sku"]: variant for variant in data["variants"]}

    assert variants["KHD-CAM-001"]["fulfillment_mode"] == "OWN_STOCK"
    assert variants["KHD-CAM-002"]["fulfillment_mode"] == "SUPPLIER_DIRECT"

    inventory_records = db_session.scalars(select(Inventory)).all()

    assert len(inventory_records) == 1

    own_stock_variant = db_session.scalar(
        select(ProductVariant).where(ProductVariant.sku == "KHD-CAM-001")
    )

    assert own_stock_variant is not None
    assert inventory_records[0].variant_id == own_stock_variant.id
    assert inventory_records[0].quantity_on_hand == 0
    assert inventory_records[0].quantity_reserved == 0


def test_duplicate_sku_returns_conflict(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_test_user(client, db_session)
    headers = {"X-CSRF-Token": csrf_token}

    first_response = client.post(
        "/products",
        json=product_payload(),
        headers=headers,
    )

    assert first_response.status_code == 201

    duplicate_payload = product_payload()
    duplicate_payload["name"] = "Outro Produto"
    duplicate_payload["variants"] = [
        {
            "sku": "KHD-CAM-001",
            "fulfillment_mode": "OWN_STOCK",
        }
    ]

    response = client.post(
        "/products",
        json=duplicate_payload,
        headers=headers,
    )

    assert response.status_code == 409


def test_update_empty_own_stock_variant_to_supplier_direct(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_test_user(client, db_session)
    headers = {"X-CSRF-Token": csrf_token}

    create_response = client.post(
        "/products",
        json=product_payload(),
        headers=headers,
    )

    product_id = create_response.json()["id"]

    variant = db_session.scalar(
        select(ProductVariant).where(ProductVariant.sku == "KHD-CAM-001")
    )

    assert variant is not None

    response = client.patch(
        f"/products/{product_id}/variants/{variant.id}",
        json={"fulfillment_mode": "SUPPLIER_DIRECT"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["fulfillment_mode"] == "SUPPLIER_DIRECT"

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )

    assert inventory is None


def test_cannot_switch_to_supplier_direct_with_physical_stock(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_test_user(client, db_session)
    headers = {"X-CSRF-Token": csrf_token}

    create_response = client.post(
        "/products",
        json=product_payload(),
        headers=headers,
    )

    product_id = create_response.json()["id"]

    variant = db_session.scalar(
        select(ProductVariant).where(ProductVariant.sku == "KHD-CAM-001")
    )

    assert variant is not None

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )

    assert inventory is not None

    inventory.quantity_on_hand = 5
    db_session.commit()

    response = client.patch(
        f"/products/{product_id}/variants/{variant.id}",
        json={"fulfillment_mode": "SUPPLIER_DIRECT"},
        headers=headers,
    )

    assert response.status_code == 409

    db_session.refresh(variant)
    db_session.refresh(inventory)

    assert variant.fulfillment_mode == "OWN_STOCK"
    assert inventory.quantity_on_hand == 5


def test_create_standalone_own_stock_variant(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_test_user(client, db_session)
    headers = {"X-CSRF-Token": csrf_token}

    create_response = client.post(
        "/products",
        json={
            "name": "Tênis Khoda",
            "base_price": "299.90",
        },
        headers=headers,
    )

    assert create_response.status_code == 201
    product_id = create_response.json()["id"]

    response = client.post(
        f"/products/{product_id}/variants",
        json={
            "sku": " khd-ten-001 ",
            "size": "40",
            "color": "Preto",
            "fulfillment_mode": "OWN_STOCK",
        },
        headers=headers,
    )

    assert response.status_code == 201
    assert response.json()["sku"] == "KHD-TEN-001"

    variant_id = response.json()["id"]

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant_id)
    )

    assert inventory is not None
    assert inventory.quantity_on_hand == 0


def test_list_and_get_products(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)

    created = client.post(
        "/products",
        json=product_payload(),
        headers={"X-CSRF-Token": csrf},
    )

    assert created.status_code == 201
    product_id = created.json()["id"]

    listed = client.get("/products?search=Camiseta")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    detail = client.get(f"/products/{product_id}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Camiseta Khoda"
    assert len(detail.json()["variants"]) == 2


def test_update_product(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)

    created = client.post(
        "/products",
        json=product_payload(),
        headers={"X-CSRF-Token": csrf},
    )

    product_id = created.json()["id"]

    response = client.patch(
        f"/products/{product_id}",
        json={
            "name": "Camiseta Khoda Premium",
            "base_price": "129.90",
        },
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Camiseta Khoda Premium"
    assert response.json()["base_price"] == "129.90"


def test_product_brand_relationship_preserves_legacy_text(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)
    legacy_payload = product_payload()
    created = client.post(
        "/products",
        json=legacy_payload,
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201
    product_id = created.json()["id"]

    brand = Brand(name="Khoda Oficial", slug="khoda-oficial")
    db_session.add(brand)
    db_session.commit()

    associated = client.patch(
        f"/products/{product_id}",
        json={"brand_id": brand.id},
        headers={"X-CSRF-Token": csrf},
    )

    assert associated.status_code == 200
    assert associated.json()["brand_id"] == brand.id
    assert associated.json()["brand"] == "Khoda"
    assert associated.json()["brand_entity"]["name"] == "Khoda Oficial"

    stored_product = db_session.get(Product, product_id)
    assert stored_product is not None
    assert stored_product.brand == "Khoda"
    assert stored_product.brand_id == brand.id


def test_product_cannot_be_assigned_inactive_brand(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)
    brand = Brand(name="Marca Inativa", slug="marca-inativa", is_active=False)
    db_session.add(brand)
    db_session.commit()

    response = client.post(
        "/products",
        json={
            "name": "Produto sem associação válida",
            "brand_id": brand.id,
            "base_price": "49.90",
        },
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 404


def test_legacy_brand_text_remains_when_product_fields_are_updated(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)
    created = client.post(
        "/products",
        json=product_payload(),
        headers={"X-CSRF-Token": csrf},
    )
    product_id = created.json()["id"]

    response = client.patch(
        f"/products/{product_id}",
        json={"name": "Nome atualizado"},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 200
    assert response.json()["brand"] == "Khoda"


def test_add_supplier_direct_variant_without_inventory(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)

    created = client.post(
        "/products",
        json={
            "name": "Tênis Khoda",
            "base_price": "299.90",
        },
        headers={"X-CSRF-Token": csrf},
    )

    product_id = created.json()["id"]

    response = client.post(
        f"/products/{product_id}/variants",
        json={
            "sku": "KHD-TEN-SD-001",
            "fulfillment_mode": "SUPPLIER_DIRECT",
        },
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 201

    variant_id = response.json()["id"]

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant_id)
    )

    assert inventory is None


def test_switch_supplier_direct_to_own_stock(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)

    created = client.post(
        "/products",
        json=product_payload(),
        headers={"X-CSRF-Token": csrf},
    )

    product_id = created.json()["id"]

    variant = db_session.scalar(
        select(ProductVariant).where(ProductVariant.sku == "KHD-CAM-002")
    )

    assert variant is not None

    response = client.patch(
        f"/products/{product_id}/variants/{variant.id}",
        json={"fulfillment_mode": "OWN_STOCK"},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 200

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant.id)
    )

    assert inventory is not None
    assert inventory.quantity_on_hand == 0


def test_product_rejects_unknown_category(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)

    response = client.post(
        "/products",
        json={
            "name": "Produto inválido",
            "category_id": 99999,
            "base_price": "49.90",
        },
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 404


def test_product_rejects_negative_price(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)

    response = client.post(
        "/products",
        json={
            "name": "Produto inválido",
            "base_price": "-10.00",
        },
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 422


def test_product_supports_multiple_sizes_under_one_product(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_test_user(client, db_session)
    headers = {"X-CSRF-Token": csrf_token}

    created = client.post(
        "/products",
        json={
            "name": "Tênis com várias numerações",
            "base_price": "299.90",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.json()
    product_id = created.json()["id"]

    for size in ("38", "39", "40", "41", "42"):
        response = client.post(
            f"/products/{product_id}/variants",
            json={
                "sku": f"KHD-TEN-{size}",
                "size": size,
                "color": "Preto",
                "price": "299.90",
                "fulfillment_mode": "OWN_STOCK",
            },
            headers=headers,
        )
        assert response.status_code == 201, response.json()

    detail = client.get(f"/products/{product_id}")

    assert detail.status_code == 200
    assert len(detail.json()["variants"]) == 5
    assert {variant["size"] for variant in detail.json()["variants"]} == {
        "38",
        "39",
        "40",
        "41",
        "42",
    }


def test_delete_product_deactivates_product_and_variants(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf_token = login_test_user(client, db_session)
    headers = {"X-CSRF-Token": csrf_token}

    created = client.post(
        "/products",
        json=product_payload(),
        headers=headers,
    )
    assert created.status_code == 201, created.json()
    product_id = created.json()["id"]

    deleted = client.delete(
        f"/products/{product_id}",
        headers=headers,
    )

    assert deleted.status_code == 200, deleted.json()
    assert deleted.json()["is_active"] is False
    assert all(variant["is_active"] is False for variant in deleted.json()["variants"])

    detail = client.get(f"/products/{product_id}")

    assert detail.status_code == 200
    assert detail.json()["is_active"] is False


def test_delete_product_requires_csrf(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_user(client, db_session)

    response = client.delete("/products/1")

    assert response.status_code == 403


def test_delete_product_deactivates_variants_and_preserves_inventory(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)
    headers = {"X-CSRF-Token": csrf}

    created = client.post(
        "/products",
        json=product_payload(),
        headers=headers,
    )
    assert created.status_code == 201, created.json()

    product_id = created.json()["id"]
    variant_ids = [item["id"] for item in created.json()["variants"]]

    inventory = db_session.scalar(
        select(Inventory).where(Inventory.variant_id == variant_ids[0])
    )
    assert inventory is not None
    inventory.quantity_on_hand = 6
    db_session.commit()

    response = client.delete(
        f"/products/{product_id}",
        headers=headers,
    )

    assert response.status_code == 200, response.json()
    assert response.json()["is_active"] is False
    assert all(not item["is_active"] for item in response.json()["variants"])

    db_session.refresh(inventory)
    assert inventory.quantity_on_hand == 6


def test_product_sync_preview_reports_missing_requirements(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)

    created = client.post(
        "/products",
        json={
            "name": "Produto para validar integração",
            "base_price": "100.00",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201

    response = client.get(
        f"/products/{created.json()['id']}/sync/preview"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ready"] is False
    assert any("marca" in issue.lower() for issue in body["issues"])
    assert any("categoria" in issue.lower() for issue in body["issues"])
    assert any("variante" in issue.lower() for issue in body["issues"])


def test_product_sync_rejects_invalid_snapshot_without_enqueue(
    client: TestClient,
    db_session: Session,
) -> None:
    csrf = login_test_user(client, db_session)

    created = client.post(
        "/products",
        json={
            "name": "Produto não pronto para envio",
            "base_price": "150.00",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 201

    product_id = created.json()["id"]
    response = client.post(
        f"/products/{product_id}/sync",
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "product_sync_not_ready"

    event = db_session.scalar(
        select(CatalogSyncOutboxEvent.id).where(
            CatalogSyncOutboxEvent.entity_type == "product",
            CatalogSyncOutboxEvent.source_id == f"product:{product_id}",
        )
    )
    assert event is None


def test_product_sync_status_requires_admin_and_returns_empty_list(
    client: TestClient,
    db_session: Session,
) -> None:
    login_test_user(client, db_session)

    response = client.get("/products/sync/status")

    assert response.status_code == 200
    assert response.json() == []


def _make_test_png(color: str = "purple") -> bytes:
    from io import BytesIO

    from PIL import Image

    output = BytesIO()
    Image.new("RGB", (120, 100), color=color).save(output, format="PNG")
    return output.getvalue()


def _make_test_gif() -> bytes:
    from io import BytesIO

    from PIL import Image

    output = BytesIO()
    Image.new("RGB", (120, 100), color="red").save(output, format="GIF")
    return output.getvalue()


def _create_product_for_image_tests(client, db_session):
    csrf_token = login_test_user(client, db_session)

    response = client.post(
        "/products",
        json=product_payload(),
        headers={"X-CSRF-Token": csrf_token},
    )
    assert response.status_code == 201

    return response.json()["id"], csrf_token


def test_product_images_upload_convert_and_set_first_as_primary(
    client,
    db_session,
    monkeypatch,
):
    from app.modules.products import routes as product_routes

    product_id, csrf_token = _create_product_for_image_tests(
        client,
        db_session,
    )
    uploaded = {}

    def fake_put(storage_key, content, sha256):
        uploaded[storage_key] = (content, sha256)

    monkeypatch.setattr(product_routes, "put_product_image", fake_put)

    response = client.post(
        f"/products/{product_id}/images",
        headers={"X-CSRF-Token": csrf_token},
        files=[
            ("files", ("frente.png", _make_test_png(), "image/png")),
            (
                "files",
                ("lateral.png", _make_test_png("blue"), "image/png"),
            ),
        ],
    )

    assert response.status_code == 201
    images = response.json()

    assert len(images) == 2
    assert images[0]["is_primary"] is True
    assert images[1]["is_primary"] is False
    assert images[0]["media_type"] == "image/webp"
    assert images[0]["alt_text"].startswith("Camiseta Khoda")
    assert images[0]["size_bytes"] > 0
    assert len(images[0]["sha256"]) == 64
    assert len(uploaded) == 2

    for storage_key, (content, digest) in uploaded.items():
        assert storage_key.startswith(
            f"catalog/khoda-admin/product:{product_id}/images/"
        )
        assert content[:4] == b"RIFF"
        assert content[8:12] == b"WEBP"
        assert len(content) <= 10 * 1024 * 1024
        assert len(digest) == 64

    listed_products = client.get("/products")
    assert listed_products.status_code == 200

    listed_product = next(
        item for item in listed_products.json()
        if item["id"] == product_id
    )
    assert len(listed_product["images"]) == 2


def test_product_images_can_change_primary_reorder_and_remove(
    client,
    db_session,
    monkeypatch,
):
    from app.modules.products import routes as product_routes

    product_id, csrf_token = _create_product_for_image_tests(
        client,
        db_session,
    )

    monkeypatch.setattr(
        product_routes,
        "put_product_image",
        lambda *_args: None,
    )
    deleted_keys = []
    monkeypatch.setattr(
        product_routes,
        "delete_product_image",
        deleted_keys.append,
    )

    upload = client.post(
        f"/products/{product_id}/images",
        headers={"X-CSRF-Token": csrf_token},
        files=[
            ("files", ("frente.png", _make_test_png(), "image/png")),
            ("files", ("lateral.png", _make_test_png("blue"), "image/png")),
        ],
    )
    assert upload.status_code == 201

    first, second = upload.json()

    promote = client.patch(
        f"/products/{product_id}/images/{second['id']}",
        json={"is_primary": True},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert promote.status_code == 200
    assert promote.json()["is_primary"] is True

    reorder = client.patch(
        f"/products/{product_id}/images/{second['id']}",
        json={"sort_order": 0},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert reorder.status_code == 200
    assert reorder.json()["sort_order"] == 0

    delete = client.delete(
        f"/products/{product_id}/images/{second['id']}",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert delete.status_code == 200
    assert delete.json() == {"deleted": True}
    assert len(deleted_keys) == 1

    remaining = client.get(f"/products/{product_id}/images")
    assert remaining.status_code == 200
    assert len(remaining.json()) == 1
    assert remaining.json()[0]["id"] == first["id"]
    assert remaining.json()[0]["is_primary"] is True


def test_product_images_reject_invalid_file(
    client,
    db_session,
    monkeypatch,
):
    from app.modules.products import routes as product_routes

    product_id, csrf_token = _create_product_for_image_tests(
        client,
        db_session,
    )

    monkeypatch.setattr(
        product_routes,
        "put_product_image",
        lambda *_args: None,
    )

    response = client.post(
        f"/products/{product_id}/images",
        headers={"X-CSRF-Token": csrf_token},
        files=[
            (
                "files",
                ("formato-nao-suportado.gif", _make_test_gif(), "image/gif"),
            ),
        ],
    )

    assert response.status_code == 422
    assert "Formato não aceito" in response.json()["detail"]


def test_product_images_return_service_unavailable_without_storage(
    client,
    db_session,
    monkeypatch,
):
    from app.core.object_storage import ObjectStorageUnavailable
    from app.modules.products import routes as product_routes

    product_id, csrf_token = _create_product_for_image_tests(
        client,
        db_session,
    )

    def unavailable(*_args):
        raise ObjectStorageUnavailable()

    monkeypatch.setattr(product_routes, "put_product_image", unavailable)

    response = client.post(
        f"/products/{product_id}/images",
        headers={"X-CSRF-Token": csrf_token},
        files=[
            ("files", ("frente.png", _make_test_png(), "image/png")),
        ],
    )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "60"
