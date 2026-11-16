from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.modules.integration_auth.models import (
    IntegrationClient,
    IntegrationCredential,
    IntegrationCredentialScope,
)


def test_brand_migration_preserves_legacy_product_brand_text() -> None:
    migration_path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "b81d2f69c4a1_add_brands_and_product_brand_fk.py"
    )
    migration_spec = spec_from_file_location("brand_migration", migration_path)
    assert migration_spec is not None
    assert migration_spec.loader is not None
    migration = module_from_spec(migration_spec)
    migration_spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")

    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE products (id INTEGER PRIMARY KEY, brand VARCHAR(120))"
                )
            )
            connection.execute(
                text("INSERT INTO products (id, brand) VALUES (1, 'Marca antiga')")
            )

            migration.op = Operations(MigrationContext.configure(connection))
            migration.upgrade()

            product = connection.execute(
                text("SELECT id, brand, brand_id FROM products WHERE id = 1")
            ).one()

            assert product.brand == "Marca antiga"
            assert product.brand_id is None
            assert inspect(connection).has_table("brands")
            assert "brand_id" in {
                column["name"] for column in inspect(connection).get_columns("products")
            }
    finally:
        engine.dispose()


def test_brand_migration_downgrade_restores_brand_names_and_removes_schema() -> None:
    migration_path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "b81d2f69c4a1_add_brands_and_product_brand_fk.py"
    )
    migration_spec = spec_from_file_location(
        "brand_downgrade_migration",
        migration_path,
    )
    assert migration_spec is not None
    assert migration_spec.loader is not None
    migration = module_from_spec(migration_spec)
    migration_spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")

    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE products (id INTEGER PRIMARY KEY, brand VARCHAR(120))"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO products (id, brand) VALUES "
                    "(1, 'Texto antigo associado'), (2, 'Texto antigo preservado')"
                )
            )

            migration.op = Operations(MigrationContext.configure(connection))
            migration.upgrade()
            connection.execute(
                text(
                    "INSERT INTO brands (id, name, slug) "
                    "VALUES (1, 'Marca normalizada', 'marca-normalizada')"
                )
            )
            connection.execute(text("UPDATE products SET brand_id = 1 WHERE id = 1"))

            migration.downgrade()

            products = connection.execute(
                text("SELECT id, brand FROM products ORDER BY id")
            ).all()
            inspector = inspect(connection)

            assert [(product.id, product.brand) for product in products] == [
                (1, "Marca normalizada"),
                (2, "Texto antigo preservado"),
            ]
            assert not inspector.has_table("brands")
            assert "brand_id" not in {
                column["name"] for column in inspector.get_columns("products")
            }
    finally:
        engine.dispose()


def test_integration_auth_migration_preserves_existing_data() -> None:
    migration_path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "f8c2e7a14d09_add_integration_auth_models.py"
    )
    migration_spec = spec_from_file_location(
        "integration_auth_migration", migration_path
    )
    assert migration_spec is not None and migration_spec.loader is not None
    migration = module_from_spec(migration_spec)
    migration_spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")

    try:
        with engine.begin() as connection:
            connection.execute(
                text("CREATE TABLE existing_data (id INTEGER PRIMARY KEY, value TEXT)")
            )
            connection.execute(
                text("INSERT INTO existing_data VALUES (1, 'preserved')")
            )
            migration.op = Operations(MigrationContext.configure(connection))
            migration.upgrade()
            inspector = inspect(connection)
            assert all(
                inspector.has_table(table)
                for table in (
                    "integration_clients",
                    "integration_credentials",
                    "integration_credential_scopes",
                )
            )
            for model in (
                IntegrationClient,
                IntegrationCredential,
                IntegrationCredentialScope,
            ):
                model_checks = {
                    constraint.name: " ".join(str(constraint.sqltext).split())
                    for constraint in model.__table__.constraints
                    if getattr(constraint, "sqltext", None) is not None
                }
                migrated_checks = {
                    constraint["name"]: " ".join(constraint["sqltext"].split())
                    for constraint in inspect(connection).get_check_constraints(
                        model.__tablename__
                    )
                }
                assert migrated_checks == model_checks
            assert (
                connection.execute(
                    text("SELECT value FROM existing_data WHERE id = 1")
                ).scalar_one()
                == "preserved"
            )
            assert (
                connection.execute(
                    text("SELECT COUNT(*) FROM integration_clients")
                ).scalar_one()
                == 0
            )
            migration.downgrade()
            assert not any(
                inspect(connection).has_table(table)
                for table in (
                    "integration_clients",
                    "integration_credentials",
                    "integration_credential_scopes",
                )
            )
            assert (
                connection.execute(
                    text("SELECT value FROM existing_data WHERE id = 1")
                ).scalar_one()
                == "preserved"
            )
    finally:
        engine.dispose()
