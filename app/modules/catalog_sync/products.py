from __future__ import annotations

from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.catalog_sync.models import CatalogSyncOutboxEvent
from app.modules.products.models import Product


def _reference_was_synchronized(
    session: Session,
    entity_type: str,
    source_id: str,
) -> bool:
    latest = session.scalar(
        select(CatalogSyncOutboxEvent)
        .where(
            CatalogSyncOutboxEvent.entity_type == entity_type,
            CatalogSyncOutboxEvent.source_id == source_id,
        )
        .order_by(CatalogSyncOutboxEvent.sequence_number.desc())
        .limit(1)
    )
    return latest is not None and latest.status == "succeeded"


def _positive_price(value: object) -> str | None:
    if value is None:
        return None

    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None

    if not amount.is_finite() or amount <= 0:
        return None

    return format(amount, ".2f")


def _numeric_size(value: object) -> str | None:
    if value is None:
        return None

    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None

    if not amount.is_finite() or amount <= 0:
        return None

    normalized = format(amount.normalize(), "f")
    if len(normalized) > 6:
        return None

    return normalized


def build_product_snapshot(
    session: Session,
    product: Product,
) -> tuple[dict | None, list[str]]:
    """Build a Storefront-compatible snapshot without guessing missing data."""
    issues: list[str] = []

    if not product.is_active:
        issues.append("O produto está inativo.")

    if product.brand_id is None or product.brand_entity is None:
        issues.append("Associe uma marca ao produto.")
    elif not product.brand_entity.is_active:
        issues.append("A marca associada está inativa.")
    elif not _reference_was_synchronized(
        session,
        "brand",
        f"brand:{product.brand_entity.id}",
    ):
        issues.append("Sincronize a marca com a loja antes do produto.")

    if product.category_id is None or product.category is None:
        issues.append("Associe uma categoria ao produto.")
    elif not product.category.is_active:
        issues.append("A categoria associada está inativa.")
    elif not _reference_was_synchronized(
        session,
        "category",
        f"category:{product.category.id}",
    ):
        issues.append("Sincronize a categoria com a loja antes do produto.")

    variants = sorted(product.variants, key=lambda item: item.id)

    if not variants:
        issues.append("Cadastre ao menos uma variante.")

    snapshot_variants: list[dict] = []
    seen_skus: set[str] = set()
    seen_combinations: set[tuple[str, str, str]] = set()

    for variant in variants:
        prefix = f"Variante {variant.sku}"

        if variant.fulfillment_mode == "SUPPLIER_DIRECT":
            issues.append(
                f"{prefix}: envio direto exige o mapeamento do fornecedor "
                "no Storefront, ainda não disponível."
            )

        if variant.supplier_offers:
            issues.append(
                f"{prefix}: existem ofertas de fornecedor. "
                "A integração de vínculos de fornecedores ainda não está disponível."
            )

        if not variant.size:
            issues.append(f"{prefix}: informe o tamanho.")
        if not variant.size_system:
            issues.append(f"{prefix}: selecione o sistema de numeração.")
        if variant.size_system not in {"BR", "US", "EU", "UK"}:
            issues.append(f"{prefix}: sistema de numeração inválido.")
        if not variant.color:
            issues.append(f"{prefix}: informe a cor.")

        size_value = _numeric_size(variant.size)
        price_value = _positive_price(variant.price)

        if variant.size and size_value is None:
            issues.append(
                f"{prefix}: o tamanho precisa ser numérico, "
                "com até duas casas decimais."
            )

        if variant.price is None:
            issues.append(f"{prefix}: informe o preço da variante.")
        elif price_value is None:
            issues.append(f"{prefix}: o preço precisa ser maior que zero.")

        sku = (variant.sku or "").strip().upper()
        if not sku or sku != variant.sku:
            issues.append(f"{prefix}: SKU inválido ou não normalizado.")
        elif sku in seen_skus:
            issues.append(f"SKU duplicado no produto: {sku}.")
        seen_skus.add(sku)

        if size_value and variant.size_system and variant.color:
            combination = (
                variant.size_system,
                size_value,
                variant.color.strip(),
            )
            if combination in seen_combinations:
                issues.append(
                    f"{prefix}: combinação de tamanho e cor duplicada."
                )
            seen_combinations.add(combination)

        if (
            size_value is None
            or not variant.size_system
            or not variant.color
            or price_value is None
            or not sku
        ):
            continue

        snapshot_variants.append(
            {
                "source_id": f"variant:{variant.id}",
                "sku": sku,
                "size": {
                    "system": variant.size_system,
                    "value": size_value,
                },
                "color": variant.color.strip(),
                "fulfillment_mode": variant.fulfillment_mode,
                "price": {
                    "amount": price_value,
                    "currency": "BRL",
                },
                "compare_at_price": None,
                "is_active": variant.is_active,
            }
        )

    if issues:
        return None, issues

    assert product.brand_entity is not None
    assert product.category is not None

    product_images = sorted(
        product.images,
        key=lambda image: (image.sort_order, str(image.id)),
    )
    snapshot_images = [
        {
            "source_id": f"image:{image.id}",
            "storage_key": image.storage_key,
            "alt_text": image.alt_text,
            "sort_order": image.sort_order,
            "is_primary": image.is_primary,
            "media_type": image.media_type,
            "size_bytes": image.size_bytes,
            "sha256": image.sha256,
        }
        for image in product_images
    ]

    snapshot = {
        "name": product.name,
        "short_description": None,
        "description": product.description,
        "brand": {
            "source_id": f"brand:{product.brand_entity.id}",
        },
        "category": {
            "source_id": f"category:{product.category.id}",
        },
        "supplier_relationships": [],
        "variants": snapshot_variants,
        "images": snapshot_images,
    }

    return snapshot, []
