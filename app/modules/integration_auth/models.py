from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class IntegrationClient(Base):
    __tablename__ = "integration_clients"
    __table_args__ = (
        CheckConstraint("code <> ''", name="ck_integration_clients_code_nonempty"),
        CheckConstraint("code = lower(code)", name="ck_integration_clients_code_lower"),
        CheckConstraint("code = trim(code)", name="ck_integration_clients_code_trim"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    credentials: Mapped[list["IntegrationCredential"]] = relationship(
        back_populates="client", passive_deletes="all"
    )


class IntegrationCredential(Base):
    __tablename__ = "integration_credentials"
    __table_args__ = (
        CheckConstraint(
            "key_id <> ''", name="ck_integration_credentials_key_id_nonempty"
        ),
        CheckConstraint(
            "pepper_version <> ''",
            name="ck_integration_credentials_pepper_version_nonempty",
        ),
        CheckConstraint(
            "pepper_version = trim(pepper_version)",
            name="ck_integration_credentials_pepper_version_trim",
        ),
        CheckConstraint(
            "length(secret_hash) = 32", name="ck_integration_credentials_hash_length"
        ),
        CheckConstraint(
            "expires_at > created_at", name="ck_integration_credentials_expiry"
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_integration_credentials_revocation",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    integration_client_id: Mapped[UUID] = mapped_column(
        ForeignKey("integration_clients.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    key_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    secret_hash: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    pepper_version: Mapped[str] = mapped_column(String(32), nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(String(255))

    client: Mapped[IntegrationClient] = relationship(back_populates="credentials")
    scopes: Mapped[list["IntegrationCredentialScope"]] = relationship(
        back_populates="credential",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class IntegrationCredentialScope(Base):
    __tablename__ = "integration_credential_scopes"
    __table_args__ = (
        CheckConstraint(
            "scope <> ''", name="ck_integration_credential_scopes_nonempty"
        ),
        CheckConstraint(
            "scope = lower(scope)", name="ck_integration_credential_scopes_lower"
        ),
        CheckConstraint(
            "scope = trim(scope)", name="ck_integration_credential_scopes_trim"
        ),
    )

    credential_id: Mapped[UUID] = mapped_column(
        ForeignKey("integration_credentials.id", ondelete="CASCADE"), primary_key=True
    )
    scope: Mapped[str] = mapped_column(String(100), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    credential: Mapped[IntegrationCredential] = relationship(back_populates="scopes")
