from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.authentication.dependencies import (
    get_current_user,
    require_csrf,
)
from app.modules.authentication.models import User
from app.modules.suppliers.models import Supplier, SupplierVariant
from app.modules.suppliers.schemas import (
    SupplierCreate,
    SupplierResponse,
    SupplierUpdate,
)

router = APIRouter(
    prefix="/suppliers",
    tags=["Suppliers"],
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


def get_supplier_or_404(db: Session, supplier_id: int) -> Supplier:
    supplier = db.get(Supplier, supplier_id)

    if supplier is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fornecedor não encontrado.",
        )

    return supplier


@router.get("", response_model=list[SupplierResponse])
def list_suppliers(
    db: DatabaseSession,
    admin: AdminUser,
    is_active: bool | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[Supplier]:
    statement = select(Supplier)

    if is_active is not None:
        statement = statement.where(Supplier.is_active == is_active)

    statement = (
        statement
        .order_by(Supplier.name, Supplier.id)
        .offset(offset)
        .limit(limit)
    )

    return list(db.scalars(statement).all())


@router.get("/{supplier_id}", response_model=SupplierResponse)
def get_supplier(
    supplier_id: int,
    db: DatabaseSession,
    admin: AdminUser,
) -> Supplier:
    return get_supplier_or_404(db, supplier_id)


@router.post(
    "",
    response_model=SupplierResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_supplier(
    payload: SupplierCreate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Supplier:
    supplier = Supplier(**payload.model_dump())

    db.add(supplier)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um fornecedor com esse documento.",
        ) from None

    db.refresh(supplier)

    return supplier


@router.patch("/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Supplier:
    supplier = get_supplier_or_404(db, supplier_id)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(supplier, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um fornecedor com esse documento.",
        ) from None

    db.refresh(supplier)

    return supplier



@router.delete(
    "/{supplier_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_supplier(
    supplier_id: int,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> None:
    supplier = get_supplier_or_404(db, supplier_id)

    offer_id = db.scalar(
        select(SupplierVariant.id)
        .where(SupplierVariant.supplier_id == supplier.id)
        .limit(1)
    )

    if offer_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Não é possível excluir um fornecedor "
                "que possui ofertas de produtos associadas."
            ),
        )

    db.delete(supplier)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível excluir o fornecedor.",
        ) from None
