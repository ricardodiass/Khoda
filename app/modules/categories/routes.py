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
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.catalog_sync.payloads import enqueue_category_sync
from app.modules.categories.models import Category
from app.modules.categories.schemas import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
)
from app.modules.products.models import Product

router = APIRouter(
    prefix="/categories",
    tags=["Categories"],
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


def get_category_or_404(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Categoria não encontrada.",
        )

    return category


def ensure_valid_parent(
    db: Session,
    parent_id: int | None,
    category_id: int | None = None,
    inactive_parent_conflict: bool = False,
) -> None:
    if parent_id is None:
        return

    current = db.get(Category, parent_id)

    if current is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Categoria pai não encontrada ou inativa.",
        )

    if not current.is_active:
        if inactive_parent_conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A hierarquia possui uma categoria inativa.",
            )

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Categoria pai não encontrada ou inativa.",
        )

    visited: set[int] = set()

    while current is not None:
        if current.id == category_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Uma categoria não pode ser descendente de si mesma.",
            )

        if current.id in visited:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A hierarquia de categorias contém um ciclo.",
            )

        visited.add(current.id)

        if not current.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A hierarquia possui uma categoria inativa.",
            )

        if current.parent_id is None:
            break

        current = db.get(Category, current.parent_id)


def ensure_no_active_children(
    db: Session,
    category: Category,
) -> None:
    active_child_id = db.scalar(
        select(Category.id)
        .where(
            Category.parent_id == category.id,
            Category.is_active.is_(True),
        )
        .limit(1)
    )

    if active_child_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Não é possível desativar uma categoria "
                "que possui subcategorias ativas."
            ),
        )


def commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível salvar a categoria.",
        ) from None


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    db: DatabaseSession,
    admin: AdminUser,
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1, max_length=120),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[Category]:
    statement = select(Category)

    if is_active is not None:
        statement = statement.where(Category.is_active == is_active)

    if search is not None:
        statement = statement.where(Category.name.ilike(f"%{search.strip()}%"))

    statement = (
        statement.order_by(Category.name, Category.id).offset(offset).limit(limit)
    )

    return list(db.scalars(statement).all())


@router.get("/{category_id}", response_model=CategoryResponse)
def get_category(
    category_id: int,
    db: DatabaseSession,
    admin: AdminUser,
) -> Category:
    return get_category_or_404(db, category_id)


@router.post(
    "",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: CategoryCreate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Category:
    ensure_valid_parent(db, payload.parent_id)

    category = Category(**payload.model_dump())

    db.add(category)

    try:
        enqueue_category_sync(db, category)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível enfileirar a sincronização da categoria.",
        ) from None

    commit_or_conflict(db)
    db.refresh(category)

    return category


@router.patch("/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Category:
    category = get_category_or_404(db, category_id)
    updates = payload.model_dump(exclude_unset=True)

    if "parent_id" in updates:
        ensure_valid_parent(
            db,
            updates["parent_id"],
            category_id=category.id,
        )
    elif updates.get("is_active") is True:
        ensure_valid_parent(
            db,
            category.parent_id,
            category_id=category.id,
            inactive_parent_conflict=True,
        )

    if updates.get("is_active") is False and category.is_active:
        ensure_no_active_children(db, category)

    for field, value in updates.items():
        setattr(category, field, value)

    try:
        enqueue_category_sync(db, category)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível enfileirar a sincronização da categoria.",
        ) from None

    commit_or_conflict(db)
    db.refresh(category)

    return category


@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_category(
    category_id: int,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> None:
    category = get_category_or_404(db, category_id)

    child_id = db.scalar(
        select(Category.id).where(Category.parent_id == category.id).limit(1)
    )

    if child_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=("Não é possível excluir uma categoria que possui subcategorias."),
        )

    product_id = db.scalar(
        select(Product.id).where(Product.category_id == category.id).limit(1)
    )

    if product_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Não é possível excluir uma categoria que possui produtos associados."
            ),
        )

    queued_event_id = db.scalar(
        select(CatalogSyncOutboxEvent.id)
        .where(
            CatalogSyncOutboxEvent.entity_type == "category",
            CatalogSyncOutboxEvent.source_id == f"category:{category.id}",
        )
        .limit(1)
    )

    if queued_event_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Esta categoria possui histórico de sincronização. "
                "Desative-a em vez de excluí-la."
            ),
        )

    db.delete(category)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível excluir a categoria.",
        ) from None
