from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

import app.modules.suppliers.models  # noqa: F401
from app.modules.inventory.models import Inventory, InventoryReservation
from app.modules.orders.models import Order, OrderStatusHistory

EXPIRATION_REASON = (
    "Pedido cancelado automaticamente porque a reserva de estoque expirou."
)


class OrderReservationExpirationError(RuntimeError):
    """Raised when expired reservations cannot be safely released."""


@dataclass(frozen=True)
class ExpirationBatchResult:
    orders_cancelled: int
    reservations_expired: int


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def expire_pending_order_reservations(
    db: Session,
    *,
    now: datetime | None = None,
    batch_size: int = 100,
) -> ExpirationBatchResult:
    """Expire reservations from pending, unpaid orders.

    The caller owns the transaction. This service only flushes changes.
    """
    if not 1 <= batch_size <= 1000:
        raise ValueError("Batch size must be between 1 and 1000.")

    current_time = _as_utc(now or datetime.now(UTC))

    has_expired_reservation = exists(
        select(InventoryReservation.id).where(
            InventoryReservation.order_id == Order.id,
            InventoryReservation.status == "ACTIVE",
            InventoryReservation.expires_at <= current_time,
        )
    )

    has_unexpired_reservation = exists(
        select(InventoryReservation.id).where(
            InventoryReservation.order_id == Order.id,
            InventoryReservation.status == "ACTIVE",
            InventoryReservation.expires_at > current_time,
        )
    )

    statement = (
        select(Order)
        .where(
            Order.status == "PENDING",
            Order.payment_status == "PENDING",
            has_expired_reservation,
            ~has_unexpired_reservation,
        )
        .order_by(Order.id)
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )

    orders = list(db.scalars(statement).all())

    if not orders:
        return ExpirationBatchResult(0, 0)

    order_ids = [order.id for order in orders]

    reservations = list(
        db.scalars(
            select(InventoryReservation)
            .where(
                InventoryReservation.order_id.in_(order_ids),
                InventoryReservation.status == "ACTIVE",
            )
            .order_by(
                InventoryReservation.variant_id,
                InventoryReservation.order_id,
            )
            .with_for_update()
        ).all()
    )

    reservations_by_order = defaultdict(list)
    for reservation in reservations:
        reservations_by_order[reservation.order_id].append(reservation)

    eligible_orders = []
    reservations_to_expire = []

    for order in orders:
        order_reservations = reservations_by_order[order.id]

        if (
            order.status != "PENDING"
            or order.payment_status != "PENDING"
            or not order_reservations
            or any(
                _as_utc(reservation.expires_at) > current_time
                for reservation in order_reservations
            )
        ):
            continue

        eligible_orders.append(order)
        reservations_to_expire.extend(order_reservations)

    if not reservations_to_expire:
        return ExpirationBatchResult(0, 0)

    quantities_by_variant = defaultdict(int)

    for reservation in reservations_to_expire:
        quantities_by_variant[reservation.variant_id] += reservation.quantity

    variant_ids = sorted(quantities_by_variant)

    inventories = list(
        db.scalars(
            select(Inventory)
            .where(Inventory.variant_id.in_(variant_ids))
            .order_by(Inventory.variant_id)
            .with_for_update()
        ).all()
    )

    inventory_by_variant = {
        inventory.variant_id: inventory for inventory in inventories
    }

    for variant_id, quantity in quantities_by_variant.items():
        inventory = inventory_by_variant.get(variant_id)

        if inventory is None:
            raise OrderReservationExpirationError(
                f"Estoque não encontrado para a variante {variant_id}."
            )

        if inventory.quantity_reserved < quantity:
            raise OrderReservationExpirationError(
                f"Quantidade reservada inconsistente para a variante {variant_id}."
            )

    for variant_id, quantity in quantities_by_variant.items():
        inventory_by_variant[variant_id].quantity_reserved -= quantity

    for reservation in reservations_to_expire:
        reservation.status = "EXPIRED"

    for order in eligible_orders:
        previous_status = order.status
        order.status = "CANCELLED"

        db.add(
            OrderStatusHistory(
                order_id=order.id,
                previous_status=previous_status,
                new_status="CANCELLED",
                reason=EXPIRATION_REASON,
                changed_by_user_id=None,
            )
        )

    db.flush()

    return ExpirationBatchResult(
        orders_cancelled=len(eligible_orders),
        reservations_expired=len(reservations_to_expire),
    )
