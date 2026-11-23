import httpx
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.modules.catalog_sync.dispatcher import dispatch_batch
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.catalog_sync.services import enqueue_catalog_sync


def _configuration() -> Settings:
    return Settings(
        database_url="sqlite://",
        storefront_base_url="https://storefront.example",
        storefront_m2m_token=SecretStr("test-m2m-token"),
    )


def _session_factory(db_session):
    return sessionmaker(
        bind=db_session.get_bind(),
        expire_on_commit=False,
    )


def _enqueue_brand(db_session, source_id: str = "brand:10"):
    event = enqueue_catalog_sync(
        db_session,
        entity_type="brand",
        source_id=source_id,
        payload={
            "schema_version": "1.0",
            "operation": "catalog_sync",
            "name": "Nike",
            "slug": "nike",
            "is_active": True,
        },
    )
    db_session.commit()
    return event


def _events(db_session):
    db_session.expire_all()
    return list(
        db_session.scalars(
            select(CatalogSyncOutboxEvent).order_by(
                CatalogSyncOutboxEvent.created_at,
                CatalogSyncOutboxEvent.sequence_number,
            )
        ).all()
    )


def test_dispatcher_sends_bearer_and_idempotency_and_completes(
    db_session,
):
    first = _enqueue_brand(db_session)
    second = _enqueue_brand(db_session)

    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert request.headers["Authorization"] == "Bearer test-m2m-token"
        assert request.headers["Idempotency-Key"]
        assert request.method == "PUT"
        assert request.url.raw_path == (b"/api/integrations/v1/brands/brand%3A10")
        return httpx.Response(
            201 if len(calls) == 1 else 200,
            json={"source_id": "brand:10"},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))

    result = dispatch_batch(
        _session_factory(db_session),
        _configuration(),
        batch_size=2,
        http_client=client,
    )

    stored = _events(db_session)
    client.close()

    assert result.attempted == 2
    assert result.succeeded == 2
    assert result.retried == 0
    assert [event.status for event in stored] == ["succeeded", "succeeded"]
    assert [event.sequence_number for event in stored] == [1, 2]
    assert first.idempotency_key != second.idempotency_key


def test_dispatcher_retries_transient_server_error(db_session):
    event = _enqueue_brand(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            503,
            json={
                "error": {
                    "code": "temporarily_unavailable",
                    "message": "Serviço temporariamente indisponível.",
                    "retryable": True,
                    "details": [],
                }
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))

    result = dispatch_batch(
        _session_factory(db_session),
        _configuration(),
        batch_size=5,
        http_client=client,
    )

    stored = _events(db_session)
    client.close()

    assert result.attempted == 1
    assert result.retried == 1
    assert stored[0].id == event.id
    assert stored[0].status == "retry"
    assert stored[0].attempt_count == 1
    assert stored[0].last_error_code == "temporarily_unavailable"
    assert stored[0].available_at is not None


def test_dispatcher_blocks_permanent_error_and_preserves_sequence(
    db_session,
):
    _enqueue_brand(db_session)
    _enqueue_brand(db_session)

    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            422,
            json={
                "error": {
                    "code": "invalid_payload",
                    "message": "Payload inválido.",
                    "retryable": False,
                    "details": [],
                }
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))

    result = dispatch_batch(
        _session_factory(db_session),
        _configuration(),
        batch_size=5,
        http_client=client,
    )

    stored = _events(db_session)
    client.close()

    assert result.attempted == 1
    assert result.blocked == 1
    assert len(calls) == 1
    assert stored[0].status == "blocked"
    assert stored[1].status == "pending"


def test_dispatcher_sends_parent_category_before_child(db_session):
    parent = enqueue_catalog_sync(
        db_session,
        entity_type="category",
        source_id="category:1",
        payload={
            "schema_version": "1.0",
            "operation": "catalog_sync",
            "name": "Calçados",
            "description": None,
            "parent": None,
            "is_active": True,
        },
    )
    child = enqueue_catalog_sync(
        db_session,
        entity_type="category",
        source_id="category:2",
        payload={
            "schema_version": "1.0",
            "operation": "catalog_sync",
            "name": "Tênis",
            "description": None,
            "parent": {"source_id": "category:1"},
            "is_active": True,
        },
    )
    db_session.commit()

    received_paths = []

    def handler(request: httpx.Request) -> httpx.Response:
        received_paths.append(request.url.raw_path)
        return httpx.Response(201, json={"accepted": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))

    result = dispatch_batch(
        _session_factory(db_session),
        _configuration(),
        batch_size=2,
        http_client=client,
    )

    stored = _events(db_session)
    client.close()

    assert result.succeeded == 2
    assert received_paths == [
        b"/api/integrations/v1/categories/category%3A1",
        b"/api/integrations/v1/categories/category%3A2",
    ]
    assert stored[0].id == parent.id
    assert stored[1].id == child.id
    assert all(event.status == "succeeded" for event in stored)
