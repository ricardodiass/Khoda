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
from app.modules.customers.schemas import (
    CustomerCreate,
    CustomerResponse,
    CustomerUpdate,
)
from app.modules.customers.services import (
    CustomerConflictError,
    CustomerNotFoundError,
    create_customer,
    get_customer,
    list_customers,
    update_customer,
)

router = APIRouter(
    prefix="/customers",
    tags=["Customers"],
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


def handle_customer_error(
    db: Session,
    error: CustomerNotFoundError | CustomerConflictError,
) -> None:
    db.rollback()

    if isinstance(error, CustomerNotFoundError):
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
            detail="Não foi possível salvar o cliente. Verifique os dados informados.",
        ) from None


@router.get("", response_model=list[CustomerResponse])
def list_customers_route(
    db: DatabaseSession,
    admin: AdminUser,
    search: str | None = Query(default=None, min_length=1, max_length=120),
    is_active: bool | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
):
    return list_customers(
        db,
        search=search,
        is_active=is_active,
        offset=offset,
        limit=limit,
    )


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer_route(
    customer_id: int,
    db: DatabaseSession,
    admin: AdminUser,
):
    try:
        return get_customer(db, customer_id)
    except CustomerNotFoundError as error:
        handle_customer_error(db, error)


@router.post(
    "",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_customer_route(
    payload: CustomerCreate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
):
    try:
        customer = create_customer(db, payload)
        commit_or_conflict(db)
        return get_customer(db, customer.id)
    except CustomerConflictError as error:
        handle_customer_error(db, error)


@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer_route(
    customer_id: int,
    payload: CustomerUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
):
    try:
        customer = update_customer(db, customer_id, payload)
        commit_or_conflict(db)
        return get_customer(db, customer.id)
    except (CustomerNotFoundError, CustomerConflictError) as error:
        handle_customer_error(db, error)
