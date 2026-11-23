from __future__ import annotations

from sqlalchemy.orm import Session

from app.modules.brands.models import Brand
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.catalog_sync.services import enqueue_catalog_sync
from app.modules.categories.models import Category


def enqueue_brand_sync(
    session: Session,
    brand: Brand,
) -> CatalogSyncOutboxEvent:
    """Queue an immutable brand snapshot in the current transaction."""
    session.flush()

    return enqueue_catalog_sync(
        session,
        entity_type="brand",
        source_id=f"brand:{brand.id}",
        payload={
            "schema_version": "1.0",
            "operation": "catalog_sync",
            "name": brand.name,
            "slug": brand.slug,
            "is_active": brand.is_active,
        },
    )


def enqueue_category_sync(
    session: Session,
    category: Category,
) -> CatalogSyncOutboxEvent:
    """Queue an immutable category snapshot in the current transaction."""
    session.flush()

    parent = (
        {"source_id": f"category:{category.parent_id}"}
        if category.parent_id is not None
        else None
    )

    return enqueue_catalog_sync(
        session,
        entity_type="category",
        source_id=f"category:{category.id}",
        payload={
            "schema_version": "1.0",
            "operation": "catalog_sync",
            "name": category.name,
            "description": category.description,
            "parent": parent,
            "is_active": category.is_active,
        },
    )
