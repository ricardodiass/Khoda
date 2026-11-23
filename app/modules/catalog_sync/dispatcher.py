from __future__ import annotations

import argparse
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.config import Settings, settings
from app.core.database import SessionLocal
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent

logger = logging.getLogger(__name__)

LEASE_SECONDS = 60
DEFAULT_BATCH_SIZE = 20
MAX_RESPONSE_BYTES = 65_536
MAX_RETRY_SECONDS = 3_600


@dataclass(frozen=True)
class DispatchLease:
    event_id: UUID
    lease_token: UUID
    http_method: str
    endpoint_path: str
    idempotency_key: str
    payload: dict
    attempt_count: int


@dataclass(frozen=True)
class DispatchBatchResult:
    attempted: int = 0
    succeeded: int = 0
    retried: int = 0
    blocked: int = 0
    reconciliation_required: int = 0
    lease_lost: int = 0


def _category_parent_ready(
    session: Session,
    event: CatalogSyncOutboxEvent,
) -> bool:
    if event.entity_type != "category":
        return True

    parent = event.payload.get("parent")
    if not isinstance(parent, dict):
        return True

    parent_source_id = parent.get("source_id")
    if not isinstance(parent_source_id, str):
        return True

    latest_parent_event = session.scalar(
        select(CatalogSyncOutboxEvent)
        .where(
            CatalogSyncOutboxEvent.entity_type == "category",
            CatalogSyncOutboxEvent.source_id == parent_source_id,
        )
        .order_by(CatalogSyncOutboxEvent.sequence_number.desc())
        .limit(1)
    )

    return latest_parent_event is None or latest_parent_event.status == "succeeded"


def _claim_next_event(
    session_factory: Callable[[], Session],
    *,
    worker_id: str,
    lease_seconds: int = LEASE_SECONDS,
) -> DispatchLease | None:
    now = datetime.now(UTC)
    previous = aliased(CatalogSyncOutboxEvent)

    has_unfinished_predecessor = exists(
        select(1)
        .select_from(previous)
        .where(
            previous.entity_type == CatalogSyncOutboxEvent.entity_type,
            previous.source_id == CatalogSyncOutboxEvent.source_id,
            previous.sequence_number < CatalogSyncOutboxEvent.sequence_number,
            previous.status != "succeeded",
        )
    )

    available = and_(
        CatalogSyncOutboxEvent.status.in_(("pending", "retry")),
        CatalogSyncOutboxEvent.available_at <= now,
    )
    expired_lease = and_(
        CatalogSyncOutboxEvent.status == "processing",
        or_(
            CatalogSyncOutboxEvent.lease_expires_at.is_(None),
            CatalogSyncOutboxEvent.lease_expires_at <= now,
        ),
    )

    statement = (
        select(CatalogSyncOutboxEvent)
        .where(
            or_(available, expired_lease),
            ~has_unfinished_predecessor,
        )
        .order_by(
            CatalogSyncOutboxEvent.created_at,
            CatalogSyncOutboxEvent.sequence_number,
        )
        .limit(50)
        .with_for_update(skip_locked=True)
    )

    with session_factory() as session:
        candidates = list(session.scalars(statement).all())

        for event in candidates:
            if not _category_parent_ready(session, event):
                continue

            token = uuid4()
            event.status = "processing"
            event.lease_owner = worker_id
            event.lease_token = token
            event.lease_expires_at = now + timedelta(seconds=lease_seconds)
            event.last_attempt_at = now
            event.attempt_count += 1

            lease = DispatchLease(
                event_id=event.id,
                lease_token=token,
                http_method=event.http_method,
                endpoint_path=event.endpoint_path,
                idempotency_key=event.idempotency_key,
                payload=dict(event.payload),
                attempt_count=event.attempt_count,
            )

            session.commit()
            return lease

        return None


def _retry_delay(
    attempt_count: int,
    retry_after: str | None = None,
) -> int:
    if retry_after:
        try:
            requested = int(retry_after)
            return max(1, min(requested, MAX_RETRY_SECONDS))
        except ValueError:
            pass

    exponent = min(max(attempt_count - 1, 0), 8)
    return min(15 * (2**exponent), MAX_RETRY_SECONDS)


def _safe_response_body(response: httpx.Response) -> dict | None:
    if len(response.content) > MAX_RESPONSE_BYTES:
        return None

    try:
        body = response.json()
    except ValueError:
        return None

    if isinstance(body, dict):
        return body

    return {"data": body}


def _valid_endpoint_path(path: str) -> bool:
    if not path.startswith("/") or path.startswith("//"):
        return False

    try:
        parsed = urlsplit(path)
    except ValueError:
        return False

    return (
        not parsed.scheme
        and not parsed.netloc
        and not parsed.query
        and not parsed.fragment
    )


def _save_outcome(
    session_factory: Callable[[], Session],
    lease: DispatchLease,
    *,
    new_status: str,
    response_status: int | None = None,
    response_body: dict | None = None,
    error_code: str | None = None,
    error_message: str | None = None,
    retry_seconds: int | None = None,
) -> bool:
    now = datetime.now(UTC)

    with session_factory() as session:
        event = session.scalar(
            select(CatalogSyncOutboxEvent)
            .where(CatalogSyncOutboxEvent.id == lease.event_id)
            .with_for_update()
        )

        if (
            event is None
            or event.status != "processing"
            or event.lease_token != lease.lease_token
        ):
            return False

        event.status = new_status
        event.response_status = response_status
        event.response_body = response_body
        event.last_error_code = error_code[:100] if error_code else None
        event.last_error_message = error_message[:2000] if error_message else None

        event.lease_owner = None
        event.lease_token = None
        event.lease_expires_at = None

        if new_status == "retry":
            event.available_at = now + timedelta(seconds=retry_seconds or 15)
            event.completed_at = None
        elif new_status in {"succeeded", "blocked"}:
            event.completed_at = now
        else:
            event.completed_at = None

        session.commit()
        return True


def _process_response(
    session_factory: Callable[[], Session],
    lease: DispatchLease,
    response: httpx.Response,
) -> str:
    body = _safe_response_body(response)
    status_code = response.status_code

    if status_code == 202:
        saved = _save_outcome(
            session_factory,
            lease,
            new_status="reconciliation_required",
            response_status=status_code,
            response_body=body,
            error_code="async_operation_pending",
            error_message=(
                "A Storefront aceitou a operação assíncrona. "
                "A consulta de conclusão ainda não está implementada."
            ),
        )
        return "reconciliation_required" if saved else "lease_lost"

    if 200 <= status_code < 300:
        if status_code != 204 and body is None:
            saved = _save_outcome(
                session_factory,
                lease,
                new_status="retry",
                response_status=status_code,
                error_code="invalid_remote_response",
                error_message="A Storefront retornou uma resposta JSON inválida.",
                retry_seconds=_retry_delay(lease.attempt_count),
            )
            return "retried" if saved else "lease_lost"

        saved = _save_outcome(
            session_factory,
            lease,
            new_status="succeeded",
            response_status=status_code,
            response_body=body,
        )
        return "succeeded" if saved else "lease_lost"

    remote_error = body.get("error", {}) if body else {}
    if not isinstance(remote_error, dict):
        remote_error = {}

    error_code = remote_error.get("code")
    if not isinstance(error_code, str) or not error_code:
        error_code = f"http_{status_code}"

    error_message = remote_error.get("message")
    if not isinstance(error_message, str) or not error_message:
        error_message = f"A Storefront recusou a solicitação (HTTP {status_code})."

    retryable = (
        status_code in {408, 425, 429}
        or status_code >= 500
        or remote_error.get("retryable") is True
    )

    if retryable:
        saved = _save_outcome(
            session_factory,
            lease,
            new_status="retry",
            response_status=status_code,
            response_body=body,
            error_code=error_code,
            error_message=error_message,
            retry_seconds=_retry_delay(
                lease.attempt_count,
                response.headers.get("Retry-After"),
            ),
        )
        return "retried" if saved else "lease_lost"

    saved = _save_outcome(
        session_factory,
        lease,
        new_status="blocked",
        response_status=status_code,
        response_body=body,
        error_code=error_code,
        error_message=error_message,
    )
    return "blocked" if saved else "lease_lost"


def dispatch_batch(
    session_factory: Callable[[], Session],
    configuration: Settings,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    worker_id: str | None = None,
    http_client: httpx.Client | None = None,
) -> DispatchBatchResult:
    if not configuration.storefront_base_url:
        raise ValueError("STOREFRONT_BASE_URL não configurada.")

    if not configuration.storefront_m2m_token:
        raise ValueError("STOREFRONT_M2M_TOKEN não configurado.")

    if not 1 <= batch_size <= 1000:
        raise ValueError("O tamanho do lote deve estar entre 1 e 1000.")

    current_worker = worker_id or f"catalog-sync-{uuid4().hex}"
    token = configuration.storefront_m2m_token.get_secret_value()

    owned_client = http_client is None
    client = http_client or httpx.Client(
        timeout=httpx.Timeout(20.0, connect=5.0),
        follow_redirects=False,
    )

    counters = {
        "attempted": 0,
        "succeeded": 0,
        "retried": 0,
        "blocked": 0,
        "reconciliation_required": 0,
        "lease_lost": 0,
    }

    try:
        for _ in range(batch_size):
            lease = _claim_next_event(
                session_factory,
                worker_id=current_worker,
            )

            if lease is None:
                break

            counters["attempted"] += 1

            if not _valid_endpoint_path(lease.endpoint_path):
                outcome = (
                    "blocked"
                    if _save_outcome(
                        session_factory,
                        lease,
                        new_status="blocked",
                        error_code="invalid_endpoint_path",
                        error_message="O caminho do endpoint é inválido.",
                    )
                    else "lease_lost"
                )
                counters[outcome] += 1
                continue

            headers = {
                "Authorization": f"Bearer {token}",
                "Idempotency-Key": lease.idempotency_key,
                "Accept": "application/json",
            }

            try:
                response = client.request(
                    lease.http_method,
                    f"{configuration.storefront_base_url}{lease.endpoint_path}",
                    json=lease.payload,
                    headers=headers,
                )
            except httpx.TimeoutException:
                saved = _save_outcome(
                    session_factory,
                    lease,
                    new_status="retry",
                    error_code="network_timeout",
                    error_message="Tempo limite excedido ao acessar a Storefront.",
                    retry_seconds=_retry_delay(lease.attempt_count),
                )
                outcome = "retried" if saved else "lease_lost"
            except httpx.TransportError:
                saved = _save_outcome(
                    session_factory,
                    lease,
                    new_status="retry",
                    error_code="network_error",
                    error_message="Falha de transporte ao acessar a Storefront.",
                    retry_seconds=_retry_delay(lease.attempt_count),
                )
                outcome = "retried" if saved else "lease_lost"
            else:
                outcome = _process_response(
                    session_factory,
                    lease,
                    response,
                )

            counters[outcome] += 1

    finally:
        if owned_client:
            client.close()

    return DispatchBatchResult(**counters)


def positive_batch_size(value: str) -> int:
    try:
        size = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "O tamanho do lote deve ser um número inteiro."
        ) from error

    if not 1 <= size <= 1000:
        raise argparse.ArgumentTypeError("O tamanho do lote deve estar entre 1 e 1000.")

    return size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Envia eventos da Outbox para a Khoda Storefront."
    )
    parser.add_argument(
        "--batch-size",
        type=positive_batch_size,
        default=DEFAULT_BATCH_SIZE,
        help="Máximo de eventos por execução (padrão: 20).",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        result = dispatch_batch(
            SessionLocal,
            settings,
            batch_size=args.batch_size,
        )
    except Exception:
        logger.exception("Falha ao executar o dispatcher da Outbox.")
        return 1

    logger.info(
        "Dispatcher finalizado: %s tentados, %s concluídos, "
        "%s retentativas, %s bloqueados, %s aguardando reconciliação.",
        result.attempted,
        result.succeeded,
        result.retried,
        result.blocked,
        result.reconciliation_required,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
