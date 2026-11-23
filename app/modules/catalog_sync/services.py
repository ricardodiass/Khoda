from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.modules.catalog_sync.models import (
    CatalogSyncCursor,
    CatalogSyncOutboxEvent,
)

_SEQUENCE_FIELDS = {
    "brand": "brand_sequence",
    "category": "category_sequence",
    "product": "product_sequence",
}

_RESOURCE_PATHS = {
    "brand": "brands",
    "category": "categories",
    "product": "products",
}


def _ensure_cursor(
    session: Session,
    *,
    entity_type: str,
    source_id: str,
) -> CatalogSyncCursor:
    bind = session.get_bind()
    dialect = bind.dialect.name

    if dialect == "postgresql":
        statement = (
            pg_insert(CatalogSyncCursor)
            .values(
                entity_type=entity_type,
                source_id=source_id,
                last_allocated_sequence=0,
            )
            .on_conflict_do_nothing(
                index_elements=["entity_type", "source_id"],
            )
        )
        session.execute(statement)

    elif dialect == "sqlite":
        statement = (
            sqlite_insert(CatalogSyncCursor)
            .values(
                entity_type=entity_type,
                source_id=source_id,
                last_allocated_sequence=0,
            )
            .on_conflict_do_nothing(
                index_elements=["entity_type", "source_id"],
            )
        )
        session.execute(statement)

    else:
        cursor = session.scalar(
            select(CatalogSyncCursor)
            .where(
                CatalogSyncCursor.entity_type == entity_type,
                CatalogSyncCursor.source_id == source_id,
            )
            .with_for_update()
        )

        if cursor is None:
            cursor = CatalogSyncCursor(
                entity_type=entity_type,
                source_id=source_id,
                last_allocated_sequence=0,
            )
            session.add(cursor)
            session.flush()

    cursor = session.scalar(
        select(CatalogSyncCursor)
        .where(
            CatalogSyncCursor.entity_type == entity_type,
            CatalogSyncCursor.source_id == source_id,
        )
        .with_for_update()
    )

    if cursor is None:
        raise RuntimeError("Não foi possível obter o cursor de sincronização.")

    return cursor


def enqueue_catalog_sync(
    session: Session,
    *,
    entity_type: str,
    source_id: str,
    payload: dict[str, Any],
) -> CatalogSyncOutboxEvent:
    """
    Register one immutable catalog command in the caller's transaction.

    The caller must commit or roll back the same transaction that modifies
    the administrative catalog record. This function never commits.
    """
    if entity_type not in _SEQUENCE_FIELDS:
        raise ValueError("Tipo de entidade não suportado.")

    if (
        not isinstance(source_id, str)
        or not source_id
        or source_id != source_id.strip()
        or len(source_id) > 255
    ):
        raise ValueError("Identificador externo inválido.")

    if not isinstance(payload, dict):
        raise ValueError("O payload deve ser um objeto JSON.")

    sequence_field = _SEQUENCE_FIELDS[entity_type]

    if sequence_field in payload:
        raise ValueError(f"O campo {sequence_field} é gerado pelo sequenciador.")

    try:
        serialized_payload = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
        )
        stored_payload = json.loads(serialized_payload)
    except (TypeError, ValueError) as error:
        raise ValueError("O payload não contém valores JSON válidos.") from error

    cursor = _ensure_cursor(
        session,
        entity_type=entity_type,
        source_id=source_id,
    )

    sequence_number = cursor.last_allocated_sequence + 1
    stored_payload[sequence_field] = sequence_number

    endpoint_path = (
        f"/api/integrations/v1/"
        f"{_RESOURCE_PATHS[entity_type]}/{quote(source_id, safe='')}"
    )

    event = CatalogSyncOutboxEvent(
        entity_type=entity_type,
        source_id=source_id,
        sequence_number=sequence_number,
        operation="catalog_sync",
        http_method="PUT",
        endpoint_path=endpoint_path,
        idempotency_key=uuid4().hex,
        payload=stored_payload,
        status="pending",
        attempt_count=0,
    )

    cursor.last_allocated_sequence = sequence_number
    session.add(event)
    session.flush()

    return event
