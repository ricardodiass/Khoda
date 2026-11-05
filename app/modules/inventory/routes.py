from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.authentication.dependencies import (
    get_current_user,
    require_csrf,
)
from app.modules.authentication.models import User
from app.modules.inventory.schemas import (
    InventoryMinimumUpdate,
    InventoryMovementCreate,
    InventoryMovementResponse,
    InventoryResponse,
    InventorySummaryResponse,
    MovementType,
)
from app.modules.inventory.services import (
    InventoryConflictError,
    InventoryNotFoundError,
    get_inventory_summary,
    list_inventory,
    list_movements,
    register_movement,
    update_minimum_quantity,
)

router = APIRouter(
    prefix="/inventory",
    tags=["Inventory"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
CsrfValidated = Annotated[None, Depends(require_csrf)]


def require_superuser(user: CurrentUser) -> User:
    if not user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso permitido somente a administradores.",
        )

    return user


AdminUser = Annotated[User, Depends(require_superuser)]


def handle_inventory_error(
    db: Session,
    error: InventoryNotFoundError | InventoryConflictError,
) -> None:
    db.rollback()

    if isinstance(error, InventoryNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from None

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(error),
    ) from None


@router.get(
    "/summary",
    response_model=InventorySummaryResponse,
)
def inventory_summary(
    db: DatabaseSession,
    admin: AdminUser,
) -> dict[str, int]:
    return get_inventory_summary(db)


@router.get(
    "/movements",
    response_model=list[InventoryMovementResponse],
)
def inventory_movements(
    db: DatabaseSession,
    admin: AdminUser,
    variant_id: int | None = Query(default=None, gt=0),
    movement_type: MovementType | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list:
    return list_movements(
        db,
        variant_id=variant_id,
        movement_type=movement_type,
        offset=offset,
        limit=limit,
    )


@router.get(
    "",
    response_model=list[InventoryResponse],
)
def inventory_list(
    db: DatabaseSession,
    admin: AdminUser,
    search: str | None = Query(default=None, min_length=1, max_length=180),
    low_stock: bool | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list:
    return list_inventory(
        db,
        search=search,
        low_stock=low_stock,
        offset=offset,
        limit=limit,
    )


@router.post(
    "/{variant_id}/movements",
    response_model=InventoryMovementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_inventory_movement(
    variant_id: int,
    payload: InventoryMovementCreate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
):
    try:
        movement = register_movement(
            db,
            variant_id=variant_id,
            payload=payload,
            user_id=admin.id,
        )
        db.commit()
        db.refresh(movement)
        return movement
    except (InventoryNotFoundError, InventoryConflictError) as error:
        handle_inventory_error(db, error)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível registrar a movimentação.",
        ) from None


@router.patch(
    "/{variant_id}/minimum",
    response_model=InventoryResponse,
)
def change_inventory_minimum(
    variant_id: int,
    payload: InventoryMinimumUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
):
    try:
        inventory = update_minimum_quantity(
            db,
            variant_id=variant_id,
            minimum_quantity=payload.minimum_quantity,
        )
        db.commit()
        db.refresh(inventory)
        return inventory
    except (InventoryNotFoundError, InventoryConflictError) as error:
        handle_inventory_error(db, error)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível atualizar o estoque mínimo.",
        ) from None
