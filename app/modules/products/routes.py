from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.modules.authentication.dependencies import (
    get_current_user,
    require_csrf,
)
from app.modules.authentication.models import User
from app.modules.brands.models import Brand
from app.modules.categories.models import Category
from app.modules.inventory.models import Inventory
from app.modules.products.models import Product, ProductVariant
from app.modules.products.schemas import (
    ProductCreate,
    ProductResponse,
    ProductUpdate,
    ProductVariantCreate,
    ProductVariantResponse,
    ProductVariantUpdate,
)

router = APIRouter(
    prefix="/products",
    tags=["Products"],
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


def get_product_or_404(db: Session, product_id: int) -> Product:
    product = db.scalar(
        select(Product)
        .options(
            selectinload(Product.variants),
            selectinload(Product.brand_entity),
        )
        .where(Product.id == product_id)
    )

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Produto não encontrado.",
        )

    return product


def ensure_active_category(db: Session, category_id: int | None) -> None:
    if category_id is None:
        return

    category = db.get(Category, category_id)

    if category is None or not category.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Categoria não encontrada ou inativa.",
        )


def ensure_active_brand(db: Session, brand_id: int | None) -> None:
    if brand_id is None:
        return

    brand = db.get(Brand, brand_id)

    if brand is None or not brand.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Marca não encontrada ou inativa.",
        )


def commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Não foi possível salvar. Verifique se o SKU já está "
                "cadastrado e se os dados relacionados são válidos."
            ),
        ) from None


@router.get("", response_model=list[ProductResponse])
def list_products(
    db: DatabaseSession,
    admin: AdminUser,
    is_active: bool | None = Query(default=None),
    category_id: int | None = Query(default=None, gt=0),
    brand_id: int | None = Query(default=None, gt=0),
    search: str | None = Query(default=None, min_length=1, max_length=180),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[Product]:
    statement = select(Product).options(
        selectinload(Product.variants),
        selectinload(Product.brand_entity),
    )

    if is_active is not None:
        statement = statement.where(Product.is_active == is_active)

    if category_id is not None:
        statement = statement.where(Product.category_id == category_id)

    if brand_id is not None:
        statement = statement.where(Product.brand_id == brand_id)

    if search:
        statement = statement.where(Product.name.ilike(f"%{search.strip()}%"))

    statement = statement.order_by(Product.name, Product.id).offset(offset).limit(limit)

    return list(db.scalars(statement).all())


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: int,
    db: DatabaseSession,
    admin: AdminUser,
) -> Product:
    return get_product_or_404(db, product_id)


@router.post(
    "",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    payload: ProductCreate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Product:
    ensure_active_category(db, payload.category_id)
    ensure_active_brand(db, payload.brand_id)

    product_data = payload.model_dump(exclude={"variants"})

    product = Product(
        **product_data,
        variants=[
            ProductVariant(**variant.model_dump()) for variant in payload.variants
        ],
    )

    db.add(product)

    try:
        db.flush()

        for variant in product.variants:
            if variant.fulfillment_mode == "OWN_STOCK":
                db.add(Inventory(variant_id=variant.id))

        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Não foi possível cadastrar o produto. "
                "Verifique se algum SKU já está cadastrado."
            ),
        ) from None

    db.refresh(product)

    return product


@router.patch("/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Product:
    product = get_product_or_404(db, product_id)

    updates = payload.model_dump(exclude_unset=True)

    if "base_price" in updates and updates["base_price"] is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="O preço base não pode ser nulo.",
        )

    if "category_id" in updates:
        ensure_active_category(db, updates["category_id"])

    if (
        "brand_id" in updates
        and updates["brand_id"] is not None
        and updates["brand_id"] != product.brand_id
    ):
        ensure_active_brand(db, updates["brand_id"])

    for field, value in updates.items():
        setattr(product, field, value)

    commit_or_conflict(db)
    db.refresh(product)

    return product


@router.post(
    "/{product_id}/variants",
    response_model=ProductVariantResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_product_variant(
    product_id: int,
    payload: ProductVariantCreate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> ProductVariant:
    get_product_or_404(db, product_id)

    variant = ProductVariant(
        product_id=product_id,
        **payload.model_dump(),
    )

    db.add(variant)

    try:
        db.flush()

        if variant.fulfillment_mode == "OWN_STOCK":
            db.add(Inventory(variant_id=variant.id))

        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este SKU já está cadastrado ou os dados são inválidos.",
        ) from None

    db.refresh(variant)

    return variant


@router.patch(
    "/{product_id}/variants/{variant_id}",
    response_model=ProductVariantResponse,
)
def update_product_variant(
    product_id: int,
    variant_id: int,
    payload: ProductVariantUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> ProductVariant:
    get_product_or_404(db, product_id)

    variant = db.scalar(
        select(ProductVariant).where(
            ProductVariant.id == variant_id,
            ProductVariant.product_id == product_id,
        )
    )

    if variant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Variante não encontrada neste produto.",
        )

    updates = payload.model_dump(exclude_unset=True)
    new_mode = updates.get("fulfillment_mode", variant.fulfillment_mode)

    inventory = db.scalar(select(Inventory).where(Inventory.variant_id == variant.id))

    if new_mode == "SUPPLIER_DIRECT" and inventory is not None:
        if inventory.quantity_on_hand > 0 or inventory.quantity_reserved > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Não é possível mudar para envio direto enquanto "
                    "existir quantidade em estoque próprio ou reservada. "
                    "Ajuste o estoque antes de alterar a modalidade."
                ),
            )

        db.delete(inventory)

    elif new_mode == "OWN_STOCK" and inventory is None:
        db.add(Inventory(variant_id=variant.id))

    for field, value in updates.items():
        setattr(variant, field, value)

    commit_or_conflict(db)
    db.refresh(variant)

    return variant


@router.delete("/{product_id}", response_model=ProductResponse)
def delete_product(
    product_id: int,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> Product:
    product = get_product_or_404(db, product_id)

    product.is_active = False

    for variant in product.variants:
        variant.is_active = False

    commit_or_conflict(db)
    db.refresh(product)

    return product
