"""add machine integration authentication models

Revision ID: f8c2e7a14d09
Revises: b81d2f69c4a1
Create Date: 2026-11-12 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f8c2e7a14d09"
down_revision: str | Sequence[str] | None = "b81d2f69c4a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "integration_clients",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("code <> ''", name="ck_integration_clients_code_nonempty"),
        sa.CheckConstraint(
            "code = lower(code)", name="ck_integration_clients_code_lower"
        ),
        sa.CheckConstraint(
            "code = trim(code)", name="ck_integration_clients_code_trim"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_integration_clients_code"),
    )
    op.create_table(
        "integration_credentials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("integration_client_id", sa.Uuid(), nullable=False),
        sa.Column("key_id", sa.String(length=64), nullable=False),
        sa.Column("secret_hash", sa.LargeBinary(), nullable=False),
        sa.Column("pepper_version", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.String(length=255), nullable=True),
        sa.CheckConstraint(
            "key_id <> ''", name="ck_integration_credentials_key_id_nonempty"
        ),
        sa.CheckConstraint(
            "pepper_version <> ''",
            name="ck_integration_credentials_pepper_version_nonempty",
        ),
        sa.CheckConstraint(
            "pepper_version = trim(pepper_version)",
            name="ck_integration_credentials_pepper_version_trim",
        ),
        sa.CheckConstraint(
            "length(secret_hash) = 32", name="ck_integration_credentials_hash_length"
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name="ck_integration_credentials_expiry"
        ),
        sa.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_integration_credentials_revocation",
        ),
        sa.ForeignKeyConstraint(
            ["integration_client_id"],
            ["integration_clients.id"],
            ondelete="RESTRICT",
            name="fk_integration_credentials_client",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_id", name="uq_integration_credentials_key_id"),
    )
    op.create_index(
        "ix_integration_credentials_integration_client_id",
        "integration_credentials",
        ["integration_client_id"],
    )
    op.create_table(
        "integration_credential_scopes",
        sa.Column("credential_id", sa.Uuid(), nullable=False),
        sa.Column("scope", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "scope <> ''", name="ck_integration_credential_scopes_nonempty"
        ),
        sa.CheckConstraint(
            "scope = lower(scope)", name="ck_integration_credential_scopes_lower"
        ),
        sa.CheckConstraint(
            "scope = trim(scope)", name="ck_integration_credential_scopes_trim"
        ),
        sa.ForeignKeyConstraint(
            ["credential_id"],
            ["integration_credentials.id"],
            ondelete="CASCADE",
            name="fk_integration_credential_scopes_credential",
        ),
        sa.PrimaryKeyConstraint("credential_id", "scope"),
    )


def downgrade() -> None:
    op.drop_table("integration_credential_scopes")
    op.drop_index(
        "ix_integration_credentials_integration_client_id",
        table_name="integration_credentials",
    )
    op.drop_table("integration_credentials")
    op.drop_table("integration_clients")
