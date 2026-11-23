import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.brands.models import Brand


class BrandSlugConflict(Exception):
    """Raised when a brand name resolves to an existing slug."""


def slugify_brand_name(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_name).strip("-").lower()

    if not slug:
        raise ValueError("O nome da marca precisa conter letras ou números.")

    return slug


def ensure_unique_brand_slug(
    db: Session,
    slug: str,
    *,
    excluding_brand_id: int | None = None,
) -> None:
    statement = select(Brand.id).where(Brand.slug == slug)

    if excluding_brand_id is not None:
        statement = statement.where(Brand.id != excluding_brand_id)

    if db.scalar(statement) is not None:
        raise BrandSlugConflict


def create_brand(db: Session, name: str) -> Brand:
    slug = slugify_brand_name(name)
    ensure_unique_brand_slug(db, slug)

    brand = Brand(name=name, slug=slug)
    db.add(brand)
    return brand


def update_brand(
    brand: Brand,
    updates: dict[str, object],
    db: Session,
    *,
    preserve_slug: bool = False,
) -> Brand:
    if "name" in updates:
        name = str(updates["name"])

        if not preserve_slug:
            slug = slugify_brand_name(name)
            ensure_unique_brand_slug(db, slug, excluding_brand_id=brand.id)
            brand.slug = slug

        brand.name = name

    if "is_active" in updates:
        brand.is_active = bool(updates["is_active"])

    return brand
