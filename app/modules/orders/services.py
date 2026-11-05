from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.customers.models import Customer
from app.modules.inventory.models import (
    Inventory,
    InventoryMovement,
    InventoryReservation,
)
from app.modules.orders.models import (
    Order,
    OrderAddress,
    OrderItem,
    OrderStatusHistory,
)
from app.modules.orders.schemas import OrderCreate
from app.modules.products.models import ProductVariant
from app.modules.suppliers.models import SupplierVariant

RESERVATION_TTL = timedelta(days=7)


class OrderNotFoundError(Exception):
    pass


class OrderConflictError(Exception):
    pass


def _generate_order_number() -> str:
    date_part = datetime.now(UTC).strftime("%Y%m%d")
    random_part = uuid4().hex[:12].upper()
    return f"KHD-{date_part}-{random_part}"


def _get_order_statement():
    return select(Order).options(
        selectinload(Order.items),
        selectinload(Order.addresses),
        selectinload(Order.status_history),
    )


def get_order(db: Session, order_id: int) -> Order:
    order = db.scalar(_get_order_statement().where(Order.id == order_id))

    if order is None:
        raise OrderNotFoundError("Pedido não encontrado.")

    return order


def list_orders(
    db: Session,
    status: str | None = None,
    customer_id: int | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[Order]:
    statement = _get_order_statement()

    if status is not None:
        statement = statement.where(Order.status == status)

    if customer_id is not None:
        statement = statement.where(Order.customer_id == customer_id)

    statement = (
        statement.order_by(Order.created_at.desc(), Order.id.desc())
        .offset(offset)
        .limit(limit)
    )

    return list(db.scalars(statement).all())


def create_order(
    db: Session,
    payload: OrderCreate,
    user_id: int,
) -> Order:
    variant_quantities: dict[int, int] = {}

    for item in payload.items:
        if item.variant_id in variant_quantities:
            raise OrderConflictError("Não repita a mesma variante no pedido.")

        variant_quantities[item.variant_id] = item.quantity

    customer = None

    if payload.customer_id is not None:
        customer = db.get(Customer, payload.customer_id)

        if customer is None or not customer.is_active:
            raise OrderConflictError("Cliente não encontrado ou inativo.")

    variant_ids = sorted(variant_quantities)

    variants_statement = (
        select(ProductVariant)
        .options(
            selectinload(ProductVariant.product),
            selectinload(ProductVariant.supplier_offers).selectinload(
                SupplierVariant.supplier
            ),
        )
        .where(ProductVariant.id.in_(variant_ids))
        .order_by(ProductVariant.id)
        .with_for_update()
    )

    variants = {variant.id: variant for variant in db.scalars(variants_statement).all()}

    if len(variants) != len(variant_ids):
        raise OrderConflictError("Uma ou mais variantes não foram encontradas.")

    prepared_items = []
    own_stock_quantities: dict[int, int] = {}

    for variant_id, quantity in variant_quantities.items():
        variant = variants[variant_id]

        if not variant.is_active or not variant.product.is_active:
            raise OrderConflictError(
                f"O produto da variante {variant.sku} está inativo."
            )

        if variant.price is None:
            raise OrderConflictError(
                f"A variante {variant.sku} não possui preço cadastrado."
            )

        if variant.fulfillment_mode not in {
            "OWN_STOCK",
            "SUPPLIER_DIRECT",
        }:
            raise OrderConflictError(
                f"Modalidade de envio inválida para {variant.sku}."
            )

        unit_cost = variant.cost_price

        if variant.fulfillment_mode == "SUPPLIER_DIRECT":
            active_offers = [
                offer
                for offer in variant.supplier_offers
                if offer.is_active and offer.supplier.is_active
            ]

            if not active_offers:
                raise OrderConflictError(
                    f"A variante {variant.sku} não possui oferta ativa de fornecedor."
                )

            preferred_offers = [offer for offer in active_offers if offer.is_preferred]

            if len(preferred_offers) > 1:
                raise OrderConflictError(
                    f"A variante {variant.sku} possui mais de "
                    "um fornecedor preferencial."
                )

            selected_offer = (
                preferred_offers[0]
                if preferred_offers
                else active_offers[0]
                if len(active_offers) == 1
                else None
            )

            if unit_cost is None and selected_offer is not None:
                unit_cost = selected_offer.cost_price

        if variant.fulfillment_mode == "OWN_STOCK":
            own_stock_quantities[variant_id] = quantity

        subtotal = variant.price * quantity

        prepared_items.append(
            {
                "variant": variant,
                "quantity": quantity,
                "unit_price": variant.price,
                "unit_cost": unit_cost,
                "subtotal": subtotal,
            }
        )

    inventory_by_variant: dict[int, Inventory] = {}

    if own_stock_quantities:
        inventory_statement = (
            select(Inventory)
            .where(Inventory.variant_id.in_(sorted(own_stock_quantities)))
            .order_by(Inventory.variant_id)
            .with_for_update()
        )

        inventory_by_variant = {
            inventory.variant_id: inventory
            for inventory in db.scalars(inventory_statement).all()
        }

        for variant_id, quantity in own_stock_quantities.items():
            inventory = inventory_by_variant.get(variant_id)

            if inventory is None:
                raise OrderConflictError(
                    f"Registro de estoque não encontrado para a variante {variant_id}."
                )

            if inventory.quantity_available < quantity:
                variant = variants[variant_id]

                raise OrderConflictError(
                    f"Estoque insuficiente para {variant.sku}. "
                    f"Disponível: {inventory.quantity_available}; "
                    f"solicitado: {quantity}."
                )

    subtotal = sum(
        (item["subtotal"] for item in prepared_items),
        Decimal("0.00"),
    )

    if payload.discount_amount > subtotal:
        raise OrderConflictError("O desconto não pode ser maior que o subtotal.")

    total_amount = subtotal - payload.discount_amount + payload.shipping_amount

    order = Order(
        customer_id=customer.id if customer else None,
        order_number=_generate_order_number(),
        status="PENDING",
        payment_status="PENDING",
        subtotal=subtotal,
        discount_amount=payload.discount_amount,
        shipping_amount=payload.shipping_amount,
        total_amount=total_amount,
        currency="BRL",
        notes=payload.notes,
        created_by_user_id=user_id,
    )

    db.add(order)
    db.flush()

    for item in prepared_items:
        variant = item["variant"]

        db.add(
            OrderItem(
                order_id=order.id,
                variant_id=variant.id,
                fulfillment_mode_snapshot=variant.fulfillment_mode,
                product_name_snapshot=variant.product.name,
                sku_snapshot=variant.sku,
                size_snapshot=variant.size,
                color_snapshot=variant.color,
                unit_price=item["unit_price"],
                unit_cost=item["unit_cost"],
                quantity=item["quantity"],
                subtotal=item["subtotal"],
            )
        )

    for address in payload.addresses:
        db.add(
            OrderAddress(
                order_id=order.id,
                **address.model_dump(),
            )
        )

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status="PENDING",
            reason="Pedido criado.",
            changed_by_user_id=user_id,
        )
    )

    expires_at = datetime.now(UTC) + RESERVATION_TTL

    for variant_id, quantity in own_stock_quantities.items():
        inventory = inventory_by_variant[variant_id]
        inventory.quantity_reserved += quantity

        db.add(
            InventoryReservation(
                order_id=order.id,
                variant_id=variant_id,
                quantity=quantity,
                status="ACTIVE",
                expires_at=expires_at,
            )
        )

    db.flush()

    return get_order(db, order.id)


ALLOWED_ORDER_TRANSITIONS = {
    "PENDING": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"PROCESSING", "CANCELLED"},
    "PROCESSING": {"SHIPPED", "CANCELLED"},
    "SHIPPED": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}


def update_order_status(
    db: Session,
    order_id: int,
    new_status: str,
    reason: str | None,
    user_id: int,
) -> Order:
    order_statement = (
        _get_order_statement().where(Order.id == order_id).with_for_update()
    )
    order = db.scalar(order_statement)

    if order is None:
        raise OrderNotFoundError("Pedido não encontrado.")

    previous_status = order.status
    allowed_statuses = ALLOWED_ORDER_TRANSITIONS.get(previous_status, set())

    if new_status not in allowed_statuses:
        raise OrderConflictError(
            f"Transição de status não permitida: {previous_status} -> {new_status}."
        )

    if new_status == "CANCELLED":
        reservations_statement = (
            select(InventoryReservation)
            .where(
                InventoryReservation.order_id == order.id,
                InventoryReservation.status == "ACTIVE",
            )
            .order_by(InventoryReservation.variant_id)
            .with_for_update()
        )
        reservations = list(db.scalars(reservations_statement).all())

        variant_ids = sorted({reservation.variant_id for reservation in reservations})

        if variant_ids:
            inventory_statement = (
                select(Inventory)
                .where(Inventory.variant_id.in_(variant_ids))
                .order_by(Inventory.variant_id)
                .with_for_update()
            )
            inventories = {
                inventory.variant_id: inventory
                for inventory in db.scalars(inventory_statement).all()
            }

            for reservation in reservations:
                inventory = inventories.get(reservation.variant_id)

                if inventory is None:
                    raise OrderConflictError(
                        "Estoque não encontrado para liberar uma reserva."
                    )

                if inventory.quantity_reserved < reservation.quantity:
                    raise OrderConflictError(
                        "A quantidade reservada é inconsistente com o pedido."
                    )

                inventory.quantity_reserved -= reservation.quantity
                reservation.status = "RELEASED"

    if new_status == "SHIPPED":
        own_stock_items = [
            item
            for item in order.items
            if item.fulfillment_mode_snapshot == "OWN_STOCK"
        ]

        if own_stock_items:
            reservations_statement = (
                select(InventoryReservation)
                .where(
                    InventoryReservation.order_id == order.id,
                    InventoryReservation.status == "ACTIVE",
                )
                .order_by(InventoryReservation.variant_id)
                .with_for_update()
            )
            reservations = list(db.scalars(reservations_statement).all())
            reservations_by_variant = {
                reservation.variant_id: reservation for reservation in reservations
            }

            expected_variant_ids = {item.variant_id for item in own_stock_items}

            if (
                None in expected_variant_ids
                or set(reservations_by_variant) != expected_variant_ids
            ):
                raise OrderConflictError(
                    "As reservas de estoque do pedido estão ausentes ou inconsistentes."
                )

            inventory_statement = (
                select(Inventory)
                .where(Inventory.variant_id.in_(sorted(expected_variant_ids)))
                .order_by(Inventory.variant_id)
                .with_for_update()
            )
            inventories = {
                inventory.variant_id: inventory
                for inventory in db.scalars(inventory_statement).all()
            }

            for item in own_stock_items:
                reservation = reservations_by_variant[item.variant_id]
                inventory = inventories.get(item.variant_id)

                if inventory is None:
                    raise OrderConflictError(
                        f"Estoque não encontrado para a variante {item.variant_id}."
                    )

                if reservation.quantity != item.quantity:
                    raise OrderConflictError(
                        "A quantidade reservada não corresponde à quantidade do pedido."
                    )

                if (
                    inventory.quantity_reserved < item.quantity
                    or inventory.quantity_on_hand < item.quantity
                ):
                    raise OrderConflictError(
                        f"Estoque inconsistente para a variante {item.variant_id}."
                    )

                inventory.quantity_on_hand -= item.quantity
                inventory.quantity_reserved -= item.quantity
                reservation.status = "CONSUMED"

                db.add(
                    InventoryMovement(
                        variant_id=item.variant_id,
                        movement_type="OUT",
                        quantity=item.quantity,
                        created_by_user_id=user_id,
                        reason=reason or f"Envio do pedido {order.order_number}.",
                        reference_type="ORDER",
                        reference_id=order.id,
                    )
                )

    order.status = new_status

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=previous_status,
            new_status=new_status,
            reason=reason,
            changed_by_user_id=user_id,
        )
    )

    db.flush()
    db.expire(order, ["status_history"])

    return get_order(db, order.id)
