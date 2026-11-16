from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4ec398a23ca2"
down_revision: str | Sequence[str] | None = "f8c2e7a14d09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def slugify_brand_name(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_name).strip("-").lower()

    if not slug:
        raise RuntimeError(f"Não foi possível gerar um slug para a marca {name!r}.")

    return slug


def upgrade() -> None:
    connection = op.get_bind()

    brands_table = sa.Table(
        "brands",
        sa.MetaData(),
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(140), nullable=False),
    )

    products = (
        connection.execute(
            sa.text(
                """
            SELECT id, brand
            FROM products
            WHERE brand IS NOT NULL
              AND trim(brand) <> ''
              AND brand_id IS NULL
            ORDER BY id
            """
            )
        )
        .mappings()
        .all()
    )

    brands_by_slug: dict[str, str] = {}
    products_to_update: list[tuple[int, str]] = []

    for product in products:
        name = product["brand"].strip()
        slug = slugify_brand_name(name)

        previous_name = brands_by_slug.get(slug)

        if previous_name is not None and previous_name != name:
            raise RuntimeError(
                f"Colisão de slug {slug!r}: {previous_name!r} e {name!r}."
            )

        brands_by_slug[slug] = name
        products_to_update.append((product["id"], slug))

    brand_ids: dict[str, int] = {}

    for slug, name in brands_by_slug.items():
        existing = (
            connection.execute(
                sa.text(
                    """
                SELECT id, name
                FROM brands
                WHERE slug = :slug
                """
                ),
                {"slug": slug},
            )
            .mappings()
            .one_or_none()
        )

        if existing is not None:
            if existing["name"] != name:
                raise RuntimeError(
                    f"O slug {slug!r} já pertence à marca "
                    f"{existing['name']!r}, não a {name!r}."
                )

            brand_ids[slug] = existing["id"]
            continue

        result = connection.execute(
            sa.insert(brands_table)
            .values(name=name, slug=slug)
            .returning(brands_table.c.id)
        )

        brand_ids[slug] = result.scalar_one()

    for product_id, slug in products_to_update:
        connection.execute(
            sa.text(
                """
                UPDATE products
                SET brand_id = :brand_id
                WHERE id = :product_id
                  AND brand_id IS NULL
                """
            ),
            {
                "brand_id": brand_ids[slug],
                "product_id": product_id,
            },
        )


def downgrade() -> None:
    # Migração de dados deliberadamente não destrutiva.
    # O campo products.brand permanece preservado.
    # A migration b81d2f69c4a1 restaura esse texto
    # antes de remover a estrutura de marcas.
    pass
