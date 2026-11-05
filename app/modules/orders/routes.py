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
from app.modules.orders.schemas import (
    OrderCreate,
    OrderResponse,
    OrderStatus,
    OrderStatusUpdate,
)
from app.modules.orders.services import (
    OrderConflictError,
    OrderNotFoundError,
    create_order,
    get_order,
    list_orders,
    update_order_status,
)

router = APIRouter(
    prefix="/orders",
    tags=["Orders"],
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


def handle_order_error(
    db: Session,
    error: OrderNotFoundError | OrderConflictError,
) -> None:
    db.rollback()

    if isinstance(error, OrderNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from None

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(error),
    ) from None


def commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível salvar o pedido. Verifique os dados informados.",
        ) from None


@router.get("", response_model=list[OrderResponse])
def list_orders_route(
    db: DatabaseSession,
    admin: AdminUser,
    order_status: OrderStatus | None = Query(default=None, alias="status"),
    customer_id: int | None = Query(default=None, gt=0),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
):
    return list_orders(
        db,
        status=order_status,
        customer_id=customer_id,
        offset=offset,
        limit=limit,
    )


@router.get("/{order_id}", response_model=OrderResponse)
def get_order_route(
    order_id: int,
    db: DatabaseSession,
    admin: AdminUser,
):
    try:
        return get_order(db, order_id)
    except OrderNotFoundError as error:
        handle_order_error(db, error)


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_order_route(
    payload: OrderCreate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
):
    try:
        order = create_order(db, payload, admin.id)
        commit_or_conflict(db)
        return get_order(db, order.id)
    except OrderConflictError as error:
        handle_order_error(db, error)


@router.patch("/{order_id}/status", response_model=OrderResponse)
def update_order_status_route(
    order_id: int,
    payload: OrderStatusUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
):
    try:
        order = update_order_status(
            db,
            order_id=order_id,
            new_status=payload.status,
            reason=payload.reason,
            user_id=admin.id,
        )
        commit_or_conflict(db)
        return get_order(db, order.id)
    except (OrderNotFoundError, OrderConflictError) as error:
        handle_order_error(db, error)
