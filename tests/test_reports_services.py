from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.modules.inventory.models import Inventory
from app.modules.orders.models import Order, OrderItem
from app.modules.products.models import Product, ProductVariant
from app.modules.reports.services import (
    get_reports_summary,
    get_stock_report,
    get_top_products,
)


def add_order(
    db: Session,
    order_number: str,
    status: str,
    created_at: datetime,
    subtotal: Decimal,
    discount: Decimal,
    shipping: Decimal,
) -> Order:
    order = Order(
        order_number=order_number,
        status=status,
        payment_status="PENDING",
        subtotal=subtotal,
        discount_amount=discount,
        shipping_amount=shipping,
        total_amount=subtotal - discount + shipping,
        currency="BRL",
        created_at=created_at,
    )
    db.add(order)
    db.flush()
    return order


def add_order_item(
    db: Session,
    order: Order,
    product_name: str,
    sku: str,
    quantity: int,
    unit_price: Decimal,
) -> None:
    db.add(
        OrderItem(
            order_id=order.id,
            fulfillment_mode_snapshot="OWN_STOCK",
            product_name_snapshot=product_name,
            sku_snapshot=sku,
            unit_price=unit_price,
            unit_cost=Decimal("20.00"),
            quantity=quantity,
            subtotal=unit_price * quantity,
        )
    )


def add_stock_variant(
    db: Session,
    product_name: str,
    sku: str,
    quantity_on_hand: int,
    quantity_reserved: int,
    minimum_quantity: int,
) -> ProductVariant:
    product = Product(
        name=product_name,
        base_price=Decimal("100.00"),
        is_active=True,
    )
    db.add(product)
    db.flush()

    variant = ProductVariant(
        product_id=product.id,
        sku=sku,
        price=Decimal("100.00"),
        cost_price=Decimal("40.00"),
        fulfillment_mode="OWN_STOCK",
        is_active=True,
    )
    db.add(variant)
    db.flush()

    db.add(
        Inventory(
            variant_id=variant.id,
            quantity_on_hand=quantity_on_hand,
            quantity_reserved=quantity_reserved,
            minimum_quantity=minimum_quantity,
        )
    )
    db.flush()

    return variant


def test_reports_summary_filters_period_and_excludes_cancelled_values(
    db_session: Session,
) -> None:
    add_order(
        db_session,
        "KHD-REPORT-BEFORE",
        "PENDING",
        datetime(2026, 11, 1, 2, 59, tzinfo=UTC),
        Decimal("900.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )

    pending = add_order(
        db_session,
        "KHD-REPORT-PENDING",
        "PENDING",
        datetime(2026, 11, 1, 3, 0, tzinfo=UTC),
        Decimal("105.00"),
        Decimal("5.00"),
        Decimal("8.00"),
    )
    add_order_item(
        db_session,
        pending,
        "Tênis Khoda",
        "KHD-TEN-001",
        2,
        Decimal("52.50"),
    )

    delivered = add_order(
        db_session,
        "KHD-REPORT-DELIVERED",
        "DELIVERED",
        datetime(2026, 11, 2, 2, 59, 59, tzinfo=UTC),
        Decimal("190.00"),
        Decimal("10.00"),
        Decimal("20.00"),
    )
    add_order_item(
        db_session,
        delivered,
        "Camiseta Khoda",
        "KHD-CAM-001",
        1,
        Decimal("190.00"),
    )

    cancelled = add_order(
        db_session,
        "KHD-REPORT-CANCELLED",
        "CANCELLED",
        datetime(2026, 11, 1, 15, 0, tzinfo=UTC),
        Decimal("50.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )
    add_order_item(
        db_session,
        cancelled,
        "Produto Cancelado",
        "KHD-CAN-001",
        9,
        Decimal("50.00"),
    )

    add_order(
        db_session,
        "KHD-REPORT-AFTER",
        "PENDING",
        datetime(2026, 11, 2, 3, 0, tzinfo=UTC),
        Decimal("800.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )

    add_stock_variant(
        db_session,
        "Estoque de Teste",
        "KHD-STOCK-001",
        quantity_on_hand=10,
        quantity_reserved=2,
        minimum_quantity=8,
    )
    db_session.commit()

    result = get_reports_summary(
        db_session,
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 1),
    )

    assert result["total_orders"] == 3
    assert result["pending_orders"] == 1
    assert result["delivered_orders"] == 1
    assert result["cancelled_orders"] == 1
    assert result["confirmed_orders"] == 0
    assert result["processing_orders"] == 0
    assert result["shipped_orders"] == 0

    assert result["non_cancelled_order_value"] == Decimal("308.00")
    assert result["non_cancelled_discounts"] == Decimal("15.00")
    assert result["non_cancelled_shipping"] == Decimal("28.00")
    assert result["non_cancelled_items"] == 3
    assert result["average_order_value"] == Decimal("154.00")

    assert result["inventory"]["total_variants"] == 1
    assert result["inventory"]["total_quantity_on_hand"] == 10
    assert result["inventory"]["total_quantity_reserved"] == 2
    assert result["inventory"]["total_quantity_available"] == 8
    assert result["inventory"]["low_stock_variants"] == 1


def test_top_products_groups_snapshots_and_excludes_cancelled_orders(
    db_session: Session,
) -> None:
    first = add_order(
        db_session,
        "KHD-TOP-001",
        "PENDING",
        datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
        Decimal("100.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )
    add_order_item(
        db_session,
        first,
        "Tênis Khoda",
        "KHD-TEN-001",
        2,
        Decimal("50.00"),
    )

    second = add_order(
        db_session,
        "KHD-TOP-002",
        "DELIVERED",
        datetime(2026, 11, 2, 2, 0, tzinfo=UTC),
        Decimal("230.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )
    add_order_item(
        db_session,
        second,
        "Tênis Khoda",
        "KHD-TEN-001",
        3,
        Decimal("50.00"),
    )
    add_order_item(
        db_session,
        second,
        "Camiseta Khoda",
        "KHD-CAM-001",
        4,
        Decimal("20.00"),
    )

    cancelled = add_order(
        db_session,
        "KHD-TOP-003",
        "CANCELLED",
        datetime(2026, 11, 2, 1, 0, tzinfo=UTC),
        Decimal("5000.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )
    add_order_item(
        db_session,
        cancelled,
        "Tênis Khoda",
        "KHD-TEN-001",
        100,
        Decimal("50.00"),
    )
    db_session.commit()

    result = get_top_products(
        db_session,
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 2),
    )

    assert len(result) == 2
    assert result[0]["sku"] == "KHD-TEN-001"
    assert result[0]["total_quantity"] == 5
    assert result[0]["total_value"] == Decimal("250.00")
    assert result[1]["sku"] == "KHD-CAM-001"
    assert result[1]["total_quantity"] == 4
    assert result[1]["total_value"] == Decimal("80.00")


def test_stock_report_filters_low_stock_and_supports_pagination(
    db_session: Session,
) -> None:
    add_stock_variant(
        db_session,
        "Produto A",
        "KHD-STOCK-A",
        quantity_on_hand=10,
        quantity_reserved=2,
        minimum_quantity=5,
    )
    add_stock_variant(
        db_session,
        "Produto B",
        "KHD-STOCK-B",
        quantity_on_hand=4,
        quantity_reserved=1,
        minimum_quantity=3,
    )
    db_session.commit()

    low_stock = get_stock_report(db_session, low_stock=True)
    normal_stock = get_stock_report(db_session, low_stock=False)
    second_page = get_stock_report(db_session, offset=1, limit=1)

    assert len(low_stock) == 1
    assert low_stock[0]["sku"] == "KHD-STOCK-B"
    assert low_stock[0]["quantity_available"] == 3

    assert len(normal_stock) == 1
    assert normal_stock[0]["sku"] == "KHD-STOCK-A"
    assert normal_stock[0]["quantity_available"] == 8

    assert len(second_page) == 1
    assert second_page[0]["sku"] == "KHD-STOCK-B"


def test_reports_reject_end_date_before_start_date(
    db_session: Session,
) -> None:
    with pytest.raises(
        ValueError,
        match="A data final não pode ser anterior à data inicial",
    ):
        get_reports_summary(
            db_session,
            start_date=date(2026, 11, 2),
            end_date=date(2026, 11, 1),
        )
