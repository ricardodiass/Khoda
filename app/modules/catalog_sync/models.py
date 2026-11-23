from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CatalogSyncCursor(Base):
    __tablename__ = "catalog_sync_cursors"

    __table_args__ = (
        UniqueConstraint(
            "entity_type",
            "source_id",
            name="uq_catalog_sync_cursors_entity_source",
        ),
        CheckConstraint(
            "entity_type IN ('brand', 'category', 'product')",
            name="ck_catalog_sync_cursors_entity_type",
        ),
        CheckConstraint(
            "length(source_id) > 0",
            name="ck_catalog_sync_cursors_source_id_nonempty",
        ),
        CheckConstraint(
            "last_allocated_sequence >= 0",
            name="ck_catalog_sync_cursors_sequence_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    entity_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    source_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    last_allocated_sequence: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class CatalogSyncOutboxEvent(Base):
    __tablename__ = "catalog_sync_outbox"

    __table_args__ = (
        UniqueConstraint(
            "entity_type",
            "source_id",
            "sequence_number",
            name="uq_catalog_sync_outbox_entity_sequence",
        ),
        UniqueConstraint(
            "idempotency_key",
            name="uq_catalog_sync_outbox_idempotency_key",
        ),
        CheckConstraint(
            "entity_type IN ('brand', 'category', 'product')",
            name="ck_catalog_sync_outbox_entity_type",
        ),
        CheckConstraint(
            "sequence_number > 0",
            name="ck_catalog_sync_outbox_sequence_positive",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_catalog_sync_outbox_attempts_nonnegative",
        ),
        CheckConstraint(
            "status IN "
            "('pending', 'processing', 'retry', 'succeeded', "
            "'blocked', 'reconciliation_required')",
            name="ck_catalog_sync_outbox_status",
        ),
        CheckConstraint(
            "http_method IN ('PUT', 'POST', 'DELETE')",
            name="ck_catalog_sync_outbox_http_method",
        ),
        CheckConstraint(
            "length(idempotency_key) > 0",
            name="ck_catalog_sync_outbox_idempotency_nonempty",
        ),
        Index(
            "ix_catalog_sync_outbox_dispatch",
            "status",
            "available_at",
            "created_at",
        ),
        Index(
            "ix_catalog_sync_outbox_lease",
            "status",
            "lease_expires_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    entity_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    source_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    sequence_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    operation: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    http_method: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
    )

    endpoint_path: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    lease_owner: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    lease_token: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    last_error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    response_status: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    response_body: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
