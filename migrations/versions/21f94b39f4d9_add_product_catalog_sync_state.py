"""add product catalog sync state

Revision ID: 21f94b39f4d9
Revises: 0e32885ae449
Create Date: 2026-11-18 16:41:48.686848
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "21f94b39f4d9"
down_revision: str | Sequence[str] | None = "0e32885ae449"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "product_variants",
        sa.Column("size_system", sa.String(length=2), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column(
            "catalog_revision",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "products",
        sa.Column("catalog_snapshot_sha256", sa.String(length=64), nullable=True),
    )
    op.create_check_constraint(
        "ck_product_variants_size_system_valid",
        "product_variants",
        "size_system IS NULL OR size_system IN ('BR', 'US', 'EU', 'UK')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_product_variants_size_system_valid",
        "product_variants",
        type_="check",
    )
    op.drop_column("products", "catalog_snapshot_sha256")
    op.drop_column("products", "catalog_revision")
    op.drop_column("product_variants", "size_system")
