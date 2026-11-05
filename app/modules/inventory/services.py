from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.modules.inventory.models import Inventory, InventoryMovement
from app.modules.inventory.schemas import InventoryMovementCreate
from app.modules.products.models import Product, ProductVariant


class InventoryNotFoundError(Exception):
    pass


class InventoryConflictError(Exception):
    pass


def get_inventory(
    db: Session,
    variant_id: int,
    lock: bool = False,
) -> Inventory:
    statement = (
        select(Inventory)
        .options(selectinload(Inventory.variant).joinedload(ProductVariant.product))
        .where(Inventory.variant_id == variant_id)
    )

    if lock:
        statement = statement.with_for_update()

    inventory = db.scalar(statement)

    if inventory is None:
        variant = db.get(ProductVariant, variant_id)

        if variant is None:
            raise InventoryNotFoundError("Variante não encontrada.")

        if variant.fulfillment_mode == "SUPPLIER_DIRECT":
            raise InventoryConflictError(
                "Esta variante é enviada diretamente pelo fornecedor "
                "e não possui estoque físico na loja."
            )

        raise InventoryNotFoundError(
            "Registro de estoque não encontrado para esta variante."
        )

    if inventory.variant.fulfillment_mode != "OWN_STOCK":
        raise InventoryConflictError(
            "Movimentações não são permitidas para variantes "
            "de envio direto pelo fornecedor."
        )

    return inventory


def list_inventory(
    db: Session,
    search: str | None = None,
    low_stock: bool | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[Inventory]:
    statement = (
        select(Inventory)
        .join(Inventory.variant)
        .join(ProductVariant.product)
        .options(selectinload(Inventory.variant).joinedload(ProductVariant.product))
    )

    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Product.name.ilike(pattern),
                ProductVariant.sku.ilike(pattern),
                ProductVariant.size.ilike(pattern),
                ProductVariant.color.ilike(pattern),
            )
        )

    available = Inventory.quantity_on_hand - Inventory.quantity_reserved

    if low_stock is True:
        statement = statement.where(available <= Inventory.minimum_quantity)
    elif low_stock is False:
        statement = statement.where(available > Inventory.minimum_quantity)

    statement = (
        statement.order_by(Product.name, ProductVariant.sku).offset(offset).limit(limit)
    )

    return list(db.scalars(statement).all())


def get_inventory_summary(db: Session) -> dict[str, int]:
    available = Inventory.quantity_on_hand - Inventory.quantity_reserved

    statement = select(
        func.count(Inventory.id).label("total_variants"),
        func.coalesce(func.sum(Inventory.quantity_on_hand), 0).label(
            "total_quantity_on_hand"
        ),
        func.coalesce(func.sum(Inventory.quantity_reserved), 0).label(
            "total_quantity_reserved"
        ),
        func.coalesce(func.sum(available), 0).label("total_quantity_available"),
        func.coalesce(
            func.sum(
                case(
                    (available <= Inventory.minimum_quantity, 1),
                    else_=0,
                )
            ),
            0,
        ).label("low_stock_variants"),
        func.coalesce(func.sum(case((available <= 0, 1), else_=0)), 0).label(
            "out_of_stock_variants"
        ),
    )

    row = db.execute(statement).one()

    return {
        "total_variants": row.total_variants,
        "total_quantity_on_hand": row.total_quantity_on_hand,
        "total_quantity_reserved": row.total_quantity_reserved,
        "total_quantity_available": row.total_quantity_available,
        "low_stock_variants": row.low_stock_variants,
        "out_of_stock_variants": row.out_of_stock_variants,
    }


def list_movements(
    db: Session,
    variant_id: int | None = None,
    movement_type: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[InventoryMovement]:
    statement = (
        select(InventoryMovement)
        .join(InventoryMovement.variant)
        .options(
            selectinload(InventoryMovement.variant).joinedload(ProductVariant.product)
        )
    )

    if variant_id is not None:
        statement = statement.where(InventoryMovement.variant_id == variant_id)

    if movement_type is not None:
        statement = statement.where(InventoryMovement.movement_type == movement_type)

    statement = (
        statement.order_by(
            InventoryMovement.created_at.desc(),
            InventoryMovement.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    )

    return list(db.scalars(statement).all())


def register_movement(
    db: Session,
    variant_id: int,
    payload: InventoryMovementCreate,
    user_id: int,
) -> InventoryMovement:
    inventory = get_inventory(db, variant_id, lock=True)

    increases_stock = payload.movement_type in {
        "IN",
        "ADJUSTMENT_IN",
        "RETURN",
    }

    if not increases_stock and inventory.quantity_available < payload.quantity:
        raise InventoryConflictError(
            "Estoque disponível insuficiente para esta movimentação."
        )

    if increases_stock:
        inventory.quantity_on_hand += payload.quantity
    else:
        inventory.quantity_on_hand -= payload.quantity

    movement = InventoryMovement(
        variant_id=variant_id,
        movement_type=payload.movement_type,
        quantity=payload.quantity,
        created_by_user_id=user_id,
        reason=payload.reason,
        reference_type=payload.reference_type,
        reference_id=payload.reference_id,
        variant=inventory.variant,
    )

    db.add(movement)
    db.flush()

    return movement


def update_minimum_quantity(
    db: Session,
    variant_id: int,
    minimum_quantity: int,
) -> Inventory:
    inventory = get_inventory(db, variant_id, lock=True)
    inventory.minimum_quantity = minimum_quantity

    db.flush()

    return inventory
