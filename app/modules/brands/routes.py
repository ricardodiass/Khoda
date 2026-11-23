from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.authentication.dependencies import get_current_user, require_csrf
from app.modules.authentication.models import User
from app.modules.brands.models import Brand
from app.modules.brands.schemas import BrandCreate, BrandResponse, BrandUpdate
from app.modules.brands.services import (
    BrandSlugConflict,
    create_brand,
    update_brand,
)
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.catalog_sync.payloads import enqueue_brand_sync

router = APIRouter(
    prefix="/brands",
    tags=["Brands"],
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


def get_brand_or_404(db: Session, brand_id: int) -> Brand:
    brand = db.get(Brand, brand_id)

    if brand is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Marca não encontrada.",
        )

    return brand


def commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma marca com esse slug.",
        ) from None


@router.get("", response_model=list[BrandResponse])
def list_brands(
    db: DatabaseSession,
    admin: AdminUser,
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1, max_length=120),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[Brand]:
    statement = select(Brand)

    if is_active is not None:
        statement = statement.where(Brand.is_active == is_active)

    if search is not None:
        statement = statement.where(Brand.name.ilike(f"%{search.strip()}%"))

    statement = statement.order_by(Brand.name, Brand.id).offset(offset).limit(limit)
    return list(db.scalars(statement).all())


@router.get("/{brand_id}", response_model=BrandResponse)
def get_brand(
    brand_id: int,
    db: DatabaseSession,
    admin: AdminUser,
) -> Brand:
    return get_brand_or_404(db, brand_id)


@router.post(
    "",
    response_model=BrandResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_brand_route(
    payload: BrandCreate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Brand:
    try:
        brand = create_brand(db, payload.name)
        enqueue_brand_sync(db, brand)
    except BrandSlugConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma marca com esse slug.",
        ) from None
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível enfileirar a sincronização da marca.",
        ) from None

    commit_or_conflict(db)
    db.refresh(brand)
    return brand


@router.patch("/{brand_id}", response_model=BrandResponse)
def update_brand_route(
    brand_id: int,
    payload: BrandUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Brand:
    brand = get_brand_or_404(db, brand_id)
    source_id = f"brand:{brand.id}"

    already_enqueued = (
        db.scalar(
            select(CatalogSyncOutboxEvent.id)
            .where(
                CatalogSyncOutboxEvent.entity_type == "brand",
                CatalogSyncOutboxEvent.source_id == source_id,
            )
            .limit(1)
        )
        is not None
    )

    try:
        update_brand(
            brand,
            payload.model_dump(exclude_unset=True),
            db,
            preserve_slug=already_enqueued,
        )
        enqueue_brand_sync(db, brand)
    except BrandSlugConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma marca com esse slug.",
        ) from None
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível enfileirar a sincronização da marca.",
        ) from None

    commit_or_conflict(db)
    db.refresh(brand)
    return brand
