import hashlib
import logging
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.database import SessionLocal, get_db
from app.core.object_storage import (
    ObjectStorageObjectNotFound,
    ObjectStorageUnavailable,
    delete_product_image,
    get_product_image,
    put_product_image,
)
from app.modules.authentication.dependencies import (
    get_current_user,
    require_csrf,
)
from app.modules.authentication.models import User
from app.modules.brands.models import Brand
from app.modules.catalog_sync.dispatcher import dispatch_batch
from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.catalog_sync.products import build_product_snapshot
from app.modules.catalog_sync.services import enqueue_catalog_sync
from app.modules.categories.models import Category
from app.modules.inventory.models import Inventory
from app.modules.products.image_service import (
    MAX_RAW_IMAGE_BYTES,
    normalize_product_image,
)
from app.modules.products.models import Product, ProductImage, ProductVariant
from app.modules.products.schemas import (
    ProductCreate,
    ProductImageResponse,
    ProductImageUpdate,
    ProductResponse,
    ProductUpdate,
    ProductVariantCreate,
    ProductVariantResponse,
    ProductVariantUpdate,
)
from app.modules.products.snapshot_hash import (
    CANONICALIZATION_VERSION,
    hash_product_snapshot,
)

logger = logging.getLogger(__name__)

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
        selectinload(Product.images),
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
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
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




MAX_PRODUCT_IMAGES = 20
MAX_IMAGE_UPLOAD_BATCH = 10
ADMIN_STORAGE_CLIENT_CODE = "khoda-admin"


def _cleanup_uploaded_images(storage_keys: list[str]) -> None:
    for storage_key in storage_keys:
        try:
            delete_product_image(storage_key)
        except ObjectStorageUnavailable:
            logger.exception(
                "Falha ao limpar objeto após upload incompleto: %s",
                storage_key,
            )


@router.get(
    "/{product_id}/images",
    response_model=list[ProductImageResponse],
)
def list_product_images(
    product_id: int,
    db: DatabaseSession,
    admin: AdminUser,
) -> list[ProductImage]:
    get_product_or_404(db, product_id)

    return list(
        db.scalars(
            select(ProductImage)
            .where(ProductImage.product_id == product_id)
            .order_by(ProductImage.sort_order, ProductImage.id)
        ).all()
    )


@router.post(
    "/{product_id}/images",
    response_model=list[ProductImageResponse],
    status_code=status.HTTP_201_CREATED,
)
def upload_product_images(
    product_id: int,
    files: Annotated[list[UploadFile], File()],
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> list[ProductImage]:
    product = get_product_or_404(db, product_id)

    if not files or len(files) > MAX_IMAGE_UPLOAD_BATCH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Envie de 1 a {MAX_IMAGE_UPLOAD_BATCH} imagens por vez.",
        )

    if len(product.images) + len(files) > MAX_PRODUCT_IMAGES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cada produto pode ter no máximo {MAX_PRODUCT_IMAGES} imagens.",
        )

    current_images = list(product.images)
    next_order = max(
        (image.sort_order for image in current_images),
        default=-1,
    ) + 1
    has_primary = any(image.is_primary for image in current_images)

    uploaded_keys: list[str] = []

    try:
        for index, upload in enumerate(files):
            raw_content = upload.file.read(MAX_RAW_IMAGE_BYTES + 1)

            if len(raw_content) > MAX_RAW_IMAGE_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="A imagem original excede o limite de 15 MB.",
                )

            try:
                webp_content = normalize_product_image(raw_content)
            except ValueError as error:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=str(error),
                ) from error

            image_id = uuid4()
            digest = hashlib.sha256(webp_content).hexdigest()
            storage_key = (
                f"catalog/{ADMIN_STORAGE_CLIENT_CODE}/"
                f"product:{product.id}/images/{image_id}.webp"
            )

            put_product_image(
                storage_key,
                webp_content,
                digest,
            )
            uploaded_keys.append(storage_key)

            original_name = PurePosixPath(
                (upload.filename or "").replace("\\", "/")
            ).stem
            alt_text = (
                f"{product.name} - {original_name}"
                if original_name
                else product.name
            )[:255]

            db.add(
                ProductImage(
                    id=image_id,
                    product_id=product.id,
                    storage_key=storage_key,
                    alt_text=alt_text,
                    sort_order=next_order + index,
                    is_primary=(not has_primary and index == 0),
                    media_type="image/webp",
                    size_bytes=len(webp_content),
                    sha256=digest,
                )
            )

        db.commit()

    except ObjectStorageUnavailable as error:
        db.rollback()
        _cleanup_uploaded_images(uploaded_keys)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Armazenamento de imagens indisponível ou não configurado.",
            headers={"Retry-After": "60"},
        ) from error
    except HTTPException:
        db.rollback()
        _cleanup_uploaded_images(uploaded_keys)
        raise
    except IntegrityError:
        db.rollback()
        _cleanup_uploaded_images(uploaded_keys)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Não foi possível registrar as imagens do produto.",
        ) from None
    except Exception:
        db.rollback()
        _cleanup_uploaded_images(uploaded_keys)
        logger.exception("Falha inesperada ao registrar imagens do produto.")
        raise

    return list(
        db.scalars(
            select(ProductImage)
            .where(ProductImage.product_id == product.id)
            .order_by(ProductImage.sort_order, ProductImage.id)
        ).all()
    )


@router.patch(
    "/{product_id}/images/{image_id}",
    response_model=ProductImageResponse,
)
def update_product_image(
    product_id: int,
    image_id: UUID,
    payload: ProductImageUpdate,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> ProductImage:
    product = get_product_or_404(db, product_id)
    image = next(
        (item for item in product.images if item.id == image_id),
        None,
    )

    if image is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Imagem não encontrada neste produto.",
        )

    updates = payload.model_dump(exclude_unset=True)

    if not updates or all(value is None for value in updates.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Informe ao menos um campo para atualizar.",
        )

    if "alt_text" in updates:
        alt_text = updates["alt_text"]
        if alt_text is None or not alt_text.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="O texto alternativo não pode ficar vazio.",
            )
        image.alt_text = alt_text.strip()

    if updates.get("sort_order") is not None:
        image.sort_order = updates["sort_order"]

    if updates.get("is_primary") is True:
        for other_image in product.images:
            other_image.is_primary = False
        db.flush()
        image.is_primary = True
    elif updates.get("is_primary") is False:
        image.is_primary = False

    commit_or_conflict(db)
    db.refresh(image)

    return image


@router.delete(
    "/{product_id}/images/{image_id}",
    status_code=status.HTTP_200_OK,
)
def remove_product_image(
    product_id: int,
    image_id: UUID,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> dict[str, bool]:
    product = get_product_or_404(db, product_id)
    image = next(
        (item for item in product.images if item.id == image_id),
        None,
    )

    if image is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Imagem não encontrada neste produto.",
        )

    storage_key = image.storage_key
    was_primary = image.is_primary

    db.delete(image)
    db.flush()

    if was_primary:
        replacement = db.scalar(
            select(ProductImage)
            .where(ProductImage.product_id == product.id)
            .order_by(ProductImage.sort_order, ProductImage.id)
            .limit(1)
        )
        if replacement is not None:
            replacement.is_primary = True

    db.commit()

    try:
        delete_product_image(storage_key)
    except ObjectStorageUnavailable:
        logger.exception(
            "Imagem removida do catálogo, mas o objeto ficou pendente de limpeza: %s",
            storage_key,
        )

    return {"deleted": True}


@router.get(
    "/{product_id}/images/{image_id}/content",
    name="admin_product_image_content",
)
def admin_product_image_content(
    product_id: int,
    image_id: UUID,
    db: DatabaseSession,
    admin: AdminUser,
) -> StreamingResponse:
    image = db.scalar(
        select(ProductImage).where(
            ProductImage.id == image_id,
            ProductImage.product_id == product_id,
        )
    )

    if image is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Imagem não encontrada.",
        )

    try:
        stored = get_product_image(image.storage_key)
    except ObjectStorageObjectNotFound as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arquivo da imagem não encontrado.",
        ) from error
    except ObjectStorageUnavailable as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Armazenamento de imagens indisponível.",
            headers={"Retry-After": "60"},
        ) from error

    body = stored.get("Body")
    metadata = stored.get("Metadata") or {}

    if (
        body is None
        or not hasattr(body, "iter_chunks")
        or stored.get("ContentType") != "image/webp"
        or stored.get("ContentLength") != image.size_bytes
        or metadata.get("sha256") != image.sha256
    ):
        if body is not None and hasattr(body, "close"):
            body.close()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Não foi possível validar a imagem armazenada.",
        )

    def stream_body():
        try:
            yield from body.iter_chunks(chunk_size=64 * 1024)
        finally:
            body.close()

    return StreamingResponse(
        stream_body(),
        media_type="image/webp",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Length": str(image.size_bytes),
        },
    )


def _get_product_for_sync(
    db: Session,
    product_id: int,
) -> Product:
    product = db.scalar(
        select(Product)
        .options(
            selectinload(Product.variants).selectinload(
                ProductVariant.supplier_offers
            ),
            selectinload(Product.brand_entity),
            selectinload(Product.category),
            selectinload(Product.images),
        )
        .where(Product.id == product_id)
    )

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Produto não encontrado.",
        )

    return product


def _latest_product_sync_event(
    db: Session,
    product_id: int,
) -> CatalogSyncOutboxEvent | None:
    return db.scalar(
        select(CatalogSyncOutboxEvent)
        .where(
            CatalogSyncOutboxEvent.entity_type == "product",
            CatalogSyncOutboxEvent.source_id == f"product:{product_id}",
        )
        .order_by(CatalogSyncOutboxEvent.sequence_number.desc())
        .limit(1)
    )


def _dispatch_catalog_sync() -> None:
    if not settings.storefront_base_url or not settings.storefront_m2m_token:
        logger.error("Integração Storefront não configurada; fila preservada.")
        return

    try:
        dispatch_batch(
            SessionLocal,
            settings,
            batch_size=50,
        )
    except Exception:
        logger.exception("Falha ao processar a fila de sincronização do catálogo.")


@router.get("/sync/status")
def product_sync_status(
    db: DatabaseSession,
    admin: AdminUser,
) -> list[dict]:
    events = db.scalars(
        select(CatalogSyncOutboxEvent)
        .where(CatalogSyncOutboxEvent.entity_type == "product")
        .order_by(
            CatalogSyncOutboxEvent.source_id,
            CatalogSyncOutboxEvent.sequence_number.desc(),
        )
    ).all()

    latest_by_product: dict[int, CatalogSyncOutboxEvent] = {}

    for event in events:
        try:
            product_id = int(event.source_id.removeprefix("product:"))
        except ValueError:
            continue

        latest_by_product.setdefault(product_id, event)

    return [
        {
            "product_id": product_id,
            "status": event.status,
            "sequence": event.sequence_number,
            "attempt_count": event.attempt_count,
            "last_error_code": event.last_error_code,
            "last_error_message": event.last_error_message,
            "response_status": event.response_status,
            "updated_at": event.updated_at,
        }
        for product_id, event in sorted(latest_by_product.items())
    ]


@router.get("/{product_id}/sync/preview")
def preview_product_sync(
    product_id: int,
    db: DatabaseSession,
    admin: AdminUser,
) -> dict:
    product = _get_product_for_sync(db, product_id)
    _, issues = build_product_snapshot(db, product)

    if not settings.storefront_base_url:
        issues.append("STOREFRONT_BASE_URL não está configurada.")
    if not settings.storefront_m2m_token:
        issues.append("STOREFRONT_M2M_TOKEN não está configurado.")

    latest = _latest_product_sync_event(db, product_id)
    if latest and latest.status in {"blocked", "reconciliation_required"}:
        issues.append(
            "A última sequência exige reconciliação antes de um novo envio. "
            "Consulte o histórico da integração."
        )

    return {
        "product_id": product.id,
        "product_name": product.name,
        "variant_count": len(product.variants),
        "ready": not issues,
        "issues": issues,
        "publication": "O produto será criado ou atualizado como rascunho.",
    }


@router.post(
    "/{product_id}/sync",
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_product_sync(
    product_id: int,
    background_tasks: BackgroundTasks,
    db: DatabaseSession,
    admin: AdminUser,
    csrf: CsrfValidated,
) -> dict:
    product = _get_product_for_sync(db, product_id)
    snapshot, issues = build_product_snapshot(db, product)

    if not settings.storefront_base_url:
        issues.append("STOREFRONT_BASE_URL não está configurada.")
    if not settings.storefront_m2m_token:
        issues.append("STOREFRONT_M2M_TOKEN não está configurado.")

    latest = _latest_product_sync_event(db, product_id)

    if latest and latest.status in {"blocked", "reconciliation_required"}:
        issues.append(
            "A última sequência exige reconciliação antes de um novo envio."
        )

    if issues or snapshot is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "product_sync_not_ready",
                "issues": issues,
            },
        )

    if latest and latest.status in {"pending", "processing", "retry"}:
        background_tasks.add_task(_dispatch_catalog_sync)
        return {
            "event_id": str(latest.id),
            "status": latest.status,
            "sequence": latest.sequence_number,
            "revision": product.catalog_revision,
            "message": "A sincronização deste produto já está na fila.",
        }

    snapshot_hash = hash_product_snapshot(snapshot)

    if product.catalog_snapshot_sha256 != snapshot_hash:
        product.catalog_revision += 1
        product.catalog_snapshot_sha256 = snapshot_hash

    if product.catalog_revision < 1:
        product.catalog_revision = 1

    source_id = f"product:{product.id}"
    payload = {
        "schema_version": "1.0",
        "snapshot_hash_version": CANONICALIZATION_VERSION,
        "operation": "catalog_sync",
        "snapshot_sha256": snapshot_hash,
        "source": {
            "product_id": source_id,
            "revision": product.catalog_revision,
            "updated_at": datetime.now(UTC).isoformat(),
        },
        "product": snapshot,
    }

    try:
        event = enqueue_catalog_sync(
            db,
            entity_type="product",
            source_id=source_id,
            payload=payload,
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Não foi possível enfileirar a sincronização do produto.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Não foi possível registrar o envio do produto.",
        ) from None

    background_tasks.add_task(_dispatch_catalog_sync)

    return {
        "event_id": str(event.id),
        "status": event.status,
        "sequence": event.sequence_number,
        "revision": product.catalog_revision,
        "message": "Produto registrado na fila de sincronização.",
    }
