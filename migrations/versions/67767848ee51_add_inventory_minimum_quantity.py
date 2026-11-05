"""add inventory minimum quantity"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "67767848ee51"
down_revision: str | Sequence[str] | None = "23ac038a39e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "inventory",
        sa.Column(
            "minimum_quantity",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )

    op.create_check_constraint(
        "ck_inventory_minimum_quantity_nonnegative",
        "inventory",
        "minimum_quantity >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_inventory_minimum_quantity_nonnegative",
        "inventory",
        type_="check",
    )

    op.drop_column("inventory", "minimum_quantity")
