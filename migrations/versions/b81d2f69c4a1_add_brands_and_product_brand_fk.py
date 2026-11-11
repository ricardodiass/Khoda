"""add brands and optional product relationship

Revision ID: b81d2f69c4a1
Revises: ce814ad453fc
Create Date: 2026-11-11 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b81d2f69c4a1"
down_revision: str | Sequence[str] | None = "ce814ad453fc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "brands",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_brands_slug"),
    )
    op.create_index("ix_brands_is_active", "brands", ["is_active"], unique=False)

    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(sa.Column("brand_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_products_brand_id", ["brand_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_products_brand_id_brands",
            "brands",
            ["brand_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE products
            SET brand = (
                SELECT brands.name
                FROM brands
                WHERE brands.id = products.brand_id
            )
            WHERE products.brand_id IS NOT NULL
              AND EXISTS (
                  SELECT 1
                  FROM brands
                  WHERE brands.id = products.brand_id
              )
            """
        )
    )

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_constraint(
            "fk_products_brand_id_brands",
            type_="foreignkey",
        )
        batch_op.drop_index("ix_products_brand_id")
        batch_op.drop_column("brand_id")
    op.drop_index("ix_brands_is_active", table_name="brands")
    op.drop_table("brands")
