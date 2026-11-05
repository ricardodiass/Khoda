from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.modules.inventory.models import Inventory
from app.modules.inventory.services import get_inventory_summary
from app.modules.orders.models import Order, OrderItem
from app.modules.products.models import Product, ProductVariant

BUSINESS_TIMEZONE = ZoneInfo("America/Sao_Paulo")


def _period_filters(
    start_date: date | None,
    end_date: date | None,
) -> list:
    if start_date is not None and end_date is not None and end_date < start_date:
        raise ValueError("A data final não pode ser anterior à data inicial.")

    conditions = []

    if start_date is not None:
        start_datetime = datetime.combine(
            start_date,
            time.min,
            tzinfo=BUSINESS_TIMEZONE,
        ).astimezone(UTC)
        conditions.append(Order.created_at >= start_datetime)

    if end_date is not None:
        end_exclusive = datetime.combine(
            end_date + timedelta(days=1),
            time.min,
            tzinfo=BUSINESS_TIMEZONE,
        ).astimezone(UTC)
        conditions.append(Order.created_at < end_exclusive)

    return conditions


def get_reports_summary(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    conditions = _period_filters(start_date, end_date)

    statement = select(
        func.count(Order.id).label("total_orders"),
        func.coalesce(
            func.sum(case((Order.status == "PENDING", 1), else_=0)),
            0,
        ).label("pending_orders"),
        func.coalesce(
            func.sum(case((Order.status == "CONFIRMED", 1), else_=0)),
            0,
        ).label("confirmed_orders"),
        func.coalesce(
            func.sum(case((Order.status == "PROCESSING", 1), else_=0)),
            0,
        ).label("processing_orders"),
        func.coalesce(
            func.sum(case((Order.status == "SHIPPED", 1), else_=0)),
            0,
        ).label("shipped_orders"),
        func.coalesce(
            func.sum(case((Order.status == "DELIVERED", 1), else_=0)),
            0,
        ).label("delivered_orders"),
        func.coalesce(
            func.sum(case((Order.status == "CANCELLED", 1), else_=0)),
            0,
        ).label("cancelled_orders"),
        func.coalesce(
            func.sum(
                case(
                    (Order.status != "CANCELLED", Order.total_amount),
                    else_=Decimal("0.00"),
                )
            ),
            Decimal("0.00"),
        ).label("non_cancelled_order_value"),
        func.coalesce(
            func.sum(
                case(
                    (Order.status != "CANCELLED", Order.discount_amount),
                    else_=Decimal("0.00"),
                )
            ),
            Decimal("0.00"),
        ).label("non_cancelled_discounts"),
        func.coalesce(
            func.sum(
                case(
                    (Order.status != "CANCELLED", Order.shipping_amount),
                    else_=Decimal("0.00"),
                )
            ),
            Decimal("0.00"),
        ).label("non_cancelled_shipping"),
        func.coalesce(
            func.sum(case((Order.status != "CANCELLED", 1), else_=0)),
            0,
        ).label("non_cancelled_order_count"),
    ).where(*conditions)

    row = db.execute(statement).one()

    item_count_statement = (
        select(func.coalesce(func.sum(OrderItem.quantity), 0))
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.status != "CANCELLED", *conditions)
    )
    non_cancelled_items = db.scalar(item_count_statement) or 0

    order_value = row.non_cancelled_order_value or Decimal("0.00")
    order_count = row.non_cancelled_order_count or 0

    average_order_value = (
        (order_value / order_count).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        if order_count
        else Decimal("0.00")
    )

    return {
        "start_date": start_date,
        "end_date": end_date,
        "total_orders": row.total_orders or 0,
        "pending_orders": row.pending_orders or 0,
        "confirmed_orders": row.confirmed_orders or 0,
        "processing_orders": row.processing_orders or 0,
        "shipped_orders": row.shipped_orders or 0,
        "delivered_orders": row.delivered_orders or 0,
        "cancelled_orders": row.cancelled_orders or 0,
        "non_cancelled_order_value": order_value,
        "non_cancelled_discounts": (row.non_cancelled_discounts or Decimal("0.00")),
        "non_cancelled_shipping": (row.non_cancelled_shipping or Decimal("0.00")),
        "non_cancelled_items": int(non_cancelled_items),
        "average_order_value": average_order_value,
        "inventory": get_inventory_summary(db),
    }


def get_top_products(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int | None = 10,
) -> list[dict]:
    statement = (
        select(
            OrderItem.product_name_snapshot.label("product_name"),
            OrderItem.sku_snapshot.label("sku"),
            func.sum(OrderItem.quantity).label("total_quantity"),
            func.coalesce(
                func.sum(OrderItem.subtotal),
                Decimal("0.00"),
            ).label("total_value"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            Order.status != "CANCELLED",
            *_period_filters(start_date, end_date),
        )
        .group_by(
            OrderItem.product_name_snapshot,
            OrderItem.sku_snapshot,
        )
        .order_by(
            func.sum(OrderItem.quantity).desc(),
            func.sum(OrderItem.subtotal).desc(),
            OrderItem.sku_snapshot,
        )
    )

    if limit is not None:
        statement = statement.limit(limit)

    return [dict(row._mapping) for row in db.execute(statement).all()]


def get_stock_report(
    db: Session,
    low_stock: bool | None = None,
    offset: int = 0,
    limit: int | None = 50,
) -> list[dict]:
    available = Inventory.quantity_on_hand - Inventory.quantity_reserved

    statement = (
        select(
            ProductVariant.id.label("variant_id"),
            Product.name.label("product_name"),
            ProductVariant.sku.label("sku"),
            ProductVariant.size.label("size"),
            ProductVariant.color.label("color"),
            Inventory.quantity_on_hand.label("quantity_on_hand"),
            Inventory.quantity_reserved.label("quantity_reserved"),
            available.label("quantity_available"),
            Inventory.minimum_quantity.label("minimum_quantity"),
            Inventory.updated_at.label("updated_at"),
        )
        .join(ProductVariant.product)
        .join(Inventory, Inventory.variant_id == ProductVariant.id)
        .where(ProductVariant.fulfillment_mode == "OWN_STOCK")
    )

    if low_stock is True:
        statement = statement.where(available <= Inventory.minimum_quantity)
    elif low_stock is False:
        statement = statement.where(available > Inventory.minimum_quantity)

    statement = statement.order_by(
        Product.name,
        ProductVariant.sku,
        ProductVariant.id,
    )

    if offset:
        statement = statement.offset(offset)

    if limit is not None:
        statement = statement.limit(limit)

    return [dict(row._mapping) for row in db.execute(statement).all()]
