from sqlalchemy import func, select

from app.modules.catalog_sync.models import (
    CatalogSyncCursor,
    CatalogSyncOutboxEvent,
)
from app.modules.catalog_sync.services import enqueue_catalog_sync


def _payload() -> dict:
    return {
        "schema_version": "1.0",
        "operation": "catalog_sync",
        "name": "Nike",
        "slug": "nike",
        "is_active": True,
    }


def test_outbox_allocates_independent_entity_sequences(db_session):
    first_brand = enqueue_catalog_sync(
        db_session,
        entity_type="brand",
        source_id="10",
        payload=_payload(),
    )
    second_brand = enqueue_catalog_sync(
        db_session,
        entity_type="brand",
        source_id="10",
        payload=_payload(),
    )
    another_brand = enqueue_catalog_sync(
        db_session,
        entity_type="brand",
        source_id="11",
        payload=_payload(),
    )
    category = enqueue_catalog_sync(
        db_session,
        entity_type="category",
        source_id="10",
        payload=_payload(),
    )
    product = enqueue_catalog_sync(
        db_session,
        entity_type="product",
        source_id="10",
        payload=_payload(),
    )

    assert first_brand.sequence_number == 1
    assert second_brand.sequence_number == 2
    assert another_brand.sequence_number == 1
    assert category.sequence_number == 1
    assert product.sequence_number == 1

    assert first_brand.payload["brand_sequence"] == 1
    assert second_brand.payload["brand_sequence"] == 2
    assert category.payload["category_sequence"] == 1
    assert product.payload["product_sequence"] == 1

    assert first_brand.endpoint_path == "/api/integrations/v1/brands/10"
    assert category.endpoint_path == "/api/integrations/v1/categories/10"
    assert product.endpoint_path == "/api/integrations/v1/products/10"


def test_outbox_generates_distinct_stable_idempotency_keys(db_session):
    first = enqueue_catalog_sync(
        db_session,
        entity_type="brand",
        source_id="10",
        payload=_payload(),
    )
    second = enqueue_catalog_sync(
        db_session,
        entity_type="brand",
        source_id="10",
        payload=_payload(),
    )

    assert first.idempotency_key
    assert second.idempotency_key
    assert len(first.idempotency_key) == 32
    assert len(second.idempotency_key) == 32
    assert first.idempotency_key != second.idempotency_key


def test_outbox_does_not_mutate_original_payload(db_session):
    payload = _payload()

    event = enqueue_catalog_sync(
        db_session,
        entity_type="brand",
        source_id="10",
        payload=payload,
    )

    assert "brand_sequence" not in payload
    assert event.payload["brand_sequence"] == 1


def test_outbox_and_cursor_rollback_together(db_session):
    enqueue_catalog_sync(
        db_session,
        entity_type="product",
        source_id="123",
        payload=_payload(),
    )

    db_session.rollback()

    outbox_count = db_session.scalar(
        select(func.count()).select_from(CatalogSyncOutboxEvent)
    )
    cursor_count = db_session.scalar(
        select(func.count()).select_from(CatalogSyncCursor)
    )

    assert outbox_count == 0
    assert cursor_count == 0


def test_outbox_rejects_invalid_source_identifier(db_session):
    for source_id in ("", " 10", "10 ", "10" * 128):
        try:
            enqueue_catalog_sync(
                db_session,
                entity_type="brand",
                source_id=source_id,
                payload=_payload(),
            )
        except ValueError:
            pass
        else:
            raise AssertionError("Identificador inválido foi aceito.")


def test_outbox_rejects_unknown_entity_type(db_session):
    try:
        enqueue_catalog_sync(
            db_session,
            entity_type="supplier",
            source_id="10",
            payload=_payload(),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Tipo de entidade inválido foi aceito.")


def test_outbox_rejects_payload_with_reserved_sequence(db_session):
    payload = _payload()
    payload["brand_sequence"] = 99

    try:
        enqueue_catalog_sync(
            db_session,
            entity_type="brand",
            source_id="10",
            payload=payload,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Sequência externa foi aceita.")
