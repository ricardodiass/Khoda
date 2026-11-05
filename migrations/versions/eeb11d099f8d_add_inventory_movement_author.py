"""add inventory movement author"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "eeb11d099f8d"
down_revision: str | Sequence[str] | None = "67767848ee51"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "inventory_movements",
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
    )

    op.create_index(
        "ix_inventory_movements_created_by_user_id",
        "inventory_movements",
        ["created_by_user_id"],
    )

    op.create_foreign_key(
        "fk_inventory_movements_created_by_user_id_users",
        "inventory_movements",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_inventory_movements_created_by_user_id_users",
        "inventory_movements",
        type_="foreignkey",
    )

    op.drop_index(
        "ix_inventory_movements_created_by_user_id",
        table_name="inventory_movements",
    )

    op.drop_column("inventory_movements", "created_by_user_id")
