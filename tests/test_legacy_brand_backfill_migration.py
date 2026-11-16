from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text


def load_migration():
    path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "4ec398a23ca2_backfill_legacy_product_brands.py"
    )
    spec = spec_from_file_location("legacy_brand_backfill", path)
    assert spec is not None and spec.loader is not None

    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def create_schema(connection):
    connection.execute(
        text("""
            CREATE TABLE brands (
                id INTEGER PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                slug VARCHAR(140) NOT NULL UNIQUE
            )
        """)
    )
    connection.execute(
        text("""
            CREATE TABLE products (
                id INTEGER PRIMARY KEY,
                name VARCHAR(180) NOT NULL,
                brand VARCHAR(120),
                brand_id INTEGER
            )
        """)
    )


def apply_migration(migration, connection):
    migration.op = Operations(MigrationContext.configure(connection))
    migration.upgrade()


def test_backfill_creates_brand_and_preserves_legacy_text():
    engine = create_engine("sqlite://")

    try:
        migration = load_migration()

        with engine.begin() as connection:
            create_schema(connection)
            connection.execute(
                text("""
                    INSERT INTO products (id, name, brand)
                    VALUES (1, 'Jordan Low 1', 'Nike')
                """)
            )

            apply_migration(migration, connection)

            product = (
                connection.execute(
                    text("""
                    SELECT brand, brand_id
                    FROM products
                    WHERE id = 1
                """)
                )
                .mappings()
                .one()
            )

            brand = (
                connection.execute(text("SELECT id, name, slug FROM brands"))
                .mappings()
                .one()
            )

            assert brand["name"] == "Nike"
            assert brand["slug"] == "nike"
            assert product["brand"] == "Nike"
            assert product["brand_id"] == brand["id"]
    finally:
        engine.dispose()


def test_backfill_reuses_existing_matching_brand():
    engine = create_engine("sqlite://")

    try:
        migration = load_migration()

        with engine.begin() as connection:
            create_schema(connection)
            connection.execute(
                text("""
                    INSERT INTO brands (id, name, slug)
                    VALUES (42, 'Nike', 'nike')
                """)
            )
            connection.execute(
                text("""
                    INSERT INTO products (id, name, brand)
                    VALUES (1, 'Jordan Low 1', 'Nike')
                """)
            )

            apply_migration(migration, connection)

            product = connection.execute(
                text("SELECT brand_id FROM products WHERE id = 1")
            ).scalar_one()

            brand_count = connection.execute(
                text("SELECT COUNT(*) FROM brands")
            ).scalar_one()

            assert product == 42
            assert brand_count == 1
    finally:
        engine.dispose()


def test_backfill_rejects_slug_collision_between_legacy_names():
    engine = create_engine("sqlite://")

    try:
        migration = load_migration()

        with pytest.raises(RuntimeError, match="Colisão de slug"):
            with engine.begin() as connection:
                create_schema(connection)
                connection.execute(
                    text("""
                        INSERT INTO products (id, name, brand)
                        VALUES
                            (1, 'Produto A', 'Nike'),
                            (2, 'Produto B', 'NIKE')
                    """)
                )

                apply_migration(migration, connection)
    finally:
        engine.dispose()


def test_backfill_rejects_existing_slug_owned_by_another_brand():
    engine = create_engine("sqlite://")

    try:
        migration = load_migration()

        with pytest.raises(RuntimeError, match="já pertence à marca"):
            with engine.begin() as connection:
                create_schema(connection)
                connection.execute(
                    text("""
                        INSERT INTO brands (id, name, slug)
                        VALUES (42, 'Outra marca', 'nike')
                    """)
                )
                connection.execute(
                    text("""
                        INSERT INTO products (id, name, brand)
                        VALUES (1, 'Jordan Low 1', 'Nike')
                    """)
                )

                apply_migration(migration, connection)
    finally:
        engine.dispose()
