from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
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
