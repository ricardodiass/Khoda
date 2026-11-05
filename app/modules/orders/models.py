from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Order(Base):
    __tablename__ = "orders"

    __table_args__ = (
        CheckConstraint(
            "status IN "
            "('PENDING', 'CONFIRMED', 'PROCESSING', 'SHIPPED', "
            "'DELIVERED', 'CANCELLED')",
            name="ck_orders_status_valid",
        ),
        CheckConstraint(
            "payment_status IN ('PENDING', 'PAID', 'FAILED', 'REFUNDED')",
            name="ck_orders_payment_status_valid",
        ),
        CheckConstraint("subtotal >= 0", name="ck_orders_subtotal_nonnegative"),
        CheckConstraint(
            "discount_amount >= 0 AND discount_amount <= subtotal",
            name="ck_orders_discount_valid",
        ),
        CheckConstraint(
            "shipping_amount >= 0",
            name="ck_orders_shipping_nonnegative",
        ),
        CheckConstraint(
            "total_amount >= 0",
            name="ck_orders_total_nonnegative",
        ),
        Index("ix_orders_status_created_at", "status", "created_at"),
        Index("ix_orders_customer_created_at", "customer_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
    )

    order_number: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    payment_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0"),
    )

    shipping_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=text("0"),
    )

    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="BRL",
        server_default=text("'BRL'"),
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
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

    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderItem.id",
    )

    addresses: Mapped[list[OrderAddress]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
    )

    status_history: Mapped[list[OrderStatusHistory]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.created_at",
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_order_items_unit_price_nonnegative",
        ),
        CheckConstraint(
            "unit_cost IS NULL OR unit_cost >= 0",
            name="ck_order_items_unit_cost_nonnegative",
        ),
        CheckConstraint(
            "subtotal >= 0",
            name="ck_order_items_subtotal_nonnegative",
        ),
        CheckConstraint(
            "fulfillment_mode_snapshot IN ('OWN_STOCK', 'SUPPLIER_DIRECT')",
            name="ck_order_items_fulfillment_mode_valid",
        ),
        Index("ix_order_items_variant_id", "variant_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )

    variant_id: Mapped[int | None] = mapped_column(
        ForeignKey("product_variants.id", ondelete="SET NULL"),
        nullable=True,
    )

    fulfillment_mode_snapshot: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    product_name_snapshot: Mapped[str] = mapped_column(
        String(180),
        nullable=False,
    )

    sku_snapshot: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    size_snapshot: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )

    color_snapshot: Mapped[str | None] = mapped_column(
        String(60),
        nullable=True,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    unit_cost: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    order: Mapped[Order] = relationship(back_populates="items")


class OrderAddress(Base):
    __tablename__ = "order_addresses"

    __table_args__ = (
        CheckConstraint(
            "address_type IN ('SHIPPING', 'BILLING')",
            name="ck_order_addresses_type_valid",
        ),
        UniqueConstraint(
            "order_id",
            "address_type",
            name="uq_order_addresses_order_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )

    address_type: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    recipient_name: Mapped[str] = mapped_column(
        String(180),
        nullable=False,
    )

    postal_code: Mapped[str] = mapped_column(
        String(9),
        nullable=False,
    )

    street: Mapped[str] = mapped_column(
        String(180),
        nullable=False,
    )

    number: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    complement: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    neighborhood: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    city: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    state: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
    )

    country: Mapped[str] = mapped_column(
        String(2),
        nullable=False,
        default="BR",
        server_default=text("'BR'"),
    )

    order: Mapped[Order] = relationship(back_populates="addresses")


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"

    __table_args__ = (
        CheckConstraint(
            "new_status IN "
            "('PENDING', 'CONFIRMED', 'PROCESSING', 'SHIPPED', "
            "'DELIVERED', 'CANCELLED')",
            name="ck_order_status_history_new_status_valid",
        ),
        Index(
            "ix_order_status_history_order_created_at",
            "order_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )

    previous_status: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    new_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    changed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    order: Mapped[Order] = relationship(back_populates="status_history")
