from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.brands.models import Brand
from app.modules.categories.models import Category

if TYPE_CHECKING:
    from app.modules.inventory.models import (
        Inventory,
        InventoryMovement,
    )
    from app.modules.suppliers.models import SupplierVariant


class Product(Base):
    __tablename__ = "products"

    __table_args__ = (
        CheckConstraint(
            "base_price >= 0",
            name="ck_products_base_price_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    brand_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "brands.id",
            ondelete="RESTRICT",
            name="fk_products_brand_id_brands",
        ),
        nullable=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(180),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    brand: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    base_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    catalog_revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    catalog_snapshot_sha256: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    category: Mapped[Category | None] = relationship(
        "Category",
        back_populates="products",
    )

    brand_entity: Mapped[Brand | None] = relationship(
        "Brand",
        back_populates="products",
    )

    variants: Mapped[list[ProductVariant]] = relationship(
        "ProductVariant",
        back_populates="product",
        passive_deletes="all",
    )

    images: Mapped[list[ProductImage]] = relationship(
        "ProductImage",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ProductVariant(Base):
    __tablename__ = "product_variants"

    __table_args__ = (
        CheckConstraint(
            "fulfillment_mode IN ('OWN_STOCK', 'SUPPLIER_DIRECT')",
            name="ck_product_variants_fulfillment_mode_valid",
        ),
        CheckConstraint(
            "sku = upper(trim(sku)) AND length(sku) > 0",
            name="ck_product_variants_sku_normalized",
        ),
        CheckConstraint(
            "price IS NULL OR price >= 0",
            name="ck_product_variants_price_nonnegative",
        ),
        CheckConstraint(
            "cost_price IS NULL OR cost_price >= 0",
            name="ck_product_variants_cost_nonnegative",
        ),
        CheckConstraint(
            "size_system IS NULL OR size_system IN ('BR', 'US', 'EU', 'UK')",
            name="ck_product_variants_size_system_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    sku: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
    )

    size: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )

    size_system: Mapped[str | None] = mapped_column(
        String(2),
        nullable=True,
    )

    color: Mapped[str | None] = mapped_column(
        String(60),
        nullable=True,
    )

    model: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    price: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    cost_price: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    barcode: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    fulfillment_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="OWN_STOCK",
        server_default=text("'OWN_STOCK'"),
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    product: Mapped[Product] = relationship(
        "Product",
        back_populates="variants",
    )

    inventory: Mapped[Inventory | None] = relationship(
        "Inventory",
        back_populates="variant",
        uselist=False,
        passive_deletes="all",
    )

    inventory_movements: Mapped[list[InventoryMovement]] = relationship(
        "InventoryMovement",
        back_populates="variant",
        passive_deletes="all",
    )

    supplier_offers: Mapped[list[SupplierVariant]] = relationship(
        "SupplierVariant",
        back_populates="variant",
        passive_deletes="all",
    )


class ProductImage(Base):
    __tablename__ = "product_images"

    __table_args__ = (
        UniqueConstraint(
            "storage_key",
            name="uq_admin_product_images_storage_key",
        ),
        CheckConstraint(
            "sort_order >= 0",
            name="ck_admin_product_images_sort_order",
        ),
        CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 10485760",
            name="ck_admin_product_images_size_bytes",
        ),
        Index(
            "uq_admin_product_images_primary_per_product",
            "product_id",
            unique=True,
            postgresql_where=text("is_primary IS TRUE"),
            sqlite_where=text("is_primary = 1"),
        ),
        Index(
            "ix_admin_product_images_product_order",
            "product_id",
            "sort_order",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    storage_key: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )

    alt_text: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    media_type: Mapped[str] = mapped_column(
        String(127),
        nullable=False,
        default="image/webp",
        server_default=text("'image/webp'"),
    )

    size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    product: Mapped[Product] = relationship(
        "Product",
        back_populates="images",
    )
