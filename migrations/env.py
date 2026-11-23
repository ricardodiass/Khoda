import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

import app.modules.assistant.models  # noqa: F401
import app.modules.authentication.models  # noqa: F401
import app.modules.brands.models  # noqa: F401
import app.modules.catalog_sync.models  # noqa: F401
import app.modules.categories.models  # noqa: F401
import app.modules.customers.models  # noqa: F401
import app.modules.integration_auth.models  # noqa: F401
import app.modules.inventory.models  # noqa: F401
import app.modules.orders.models  # noqa: F401
import app.modules.products.models  # noqa: F401
import app.modules.store.models  # noqa: F401
import app.modules.suppliers.models  # noqa: F401
from app.core.config import settings
from app.core.database import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
database_url = os.environ.get("MIGRATION_DATABASE_URL") or settings.database_url


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        database_url,
        poolclass=pool.NullPool,
    )

    try:
        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
