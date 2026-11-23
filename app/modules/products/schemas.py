from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.modules.brands.schemas import BrandReference

FulfillmentMode = Literal["OWN_STOCK", "SUPPLIER_DIRECT"]
SizeSystem = Literal["BR", "US", "EU", "UK"]


class ProductVariantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str = Field(min_length=1, max_length=64)
    size: str | None = Field(default=None, max_length=40)
    size_system: SizeSystem | None = None
    color: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=120)
    price: Decimal | None = Field(default=None, ge=0)
    cost_price: Decimal | None = Field(default=None, ge=0)
    barcode: str | None = Field(default=None, max_length=64)
    fulfillment_mode: FulfillmentMode = "OWN_STOCK"

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str) -> str:
        normalized = value.strip().upper()

        if not normalized:
            raise ValueError("O SKU é obrigatório.")

        return normalized

    @field_validator("size", "color", "model", "barcode")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=180)
    category_id: int | None = None
    brand_id: int | None = Field(default=None, gt=0)
    description: str | None = None
    # Legacy free-text value; retained for existing records and API clients.
    brand: str | None = Field(default=None, max_length=120)
    base_price: Decimal = Field(ge=0)
    is_active: bool = True
    variants: list[ProductVariantCreate] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("O nome do produto é obrigatório.")

        return normalized

    @field_validator("description", "brand")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=180)
    category_id: int | None = None
    brand_id: int | None = Field(default=None, gt=0)
    description: str | None = None
    # Legacy free-text value; retained for existing records and API clients.
    brand: str | None = Field(default=None, max_length=120)
    base_price: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("O nome do produto não pode ser nulo.")

        normalized = value.strip()

        if not normalized:
            raise ValueError("O nome do produto é obrigatório.")

        return normalized

    @field_validator("is_active")
    @classmethod
    def validate_active_status(cls, value: bool | None) -> bool:
        if value is None:
            raise ValueError("A situação do produto não pode ser nula.")

        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "ProductUpdate":
        if not self.model_fields_set:
            raise ValueError("Informe pelo menos um campo para atualizar.")

        return self


class ProductVariantUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str | None = Field(default=None, min_length=1, max_length=64)
    size: str | None = Field(default=None, max_length=40)
    size_system: SizeSystem | None = None
    color: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=120)
    price: Decimal | None = Field(default=None, ge=0)
    cost_price: Decimal | None = Field(default=None, ge=0)
    barcode: str | None = Field(default=None, max_length=64)
    fulfillment_mode: FulfillmentMode | None = None
    is_active: bool | None = None

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("O SKU não pode ser nulo.")

        normalized = value.strip().upper()

        if not normalized:
            raise ValueError("O SKU é obrigatório.")

        return normalized

    @field_validator("size", "color", "model", "barcode")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None

    @field_validator("fulfillment_mode")
    @classmethod
    def validate_fulfillment_mode(
        cls,
        value: FulfillmentMode | None,
    ) -> FulfillmentMode:
        if value is None:
            raise ValueError("A modalidade de atendimento não pode ser nula.")

        return value

    @field_validator("is_active")
    @classmethod
    def validate_active_status(cls, value: bool | None) -> bool:
        if value is None:
            raise ValueError("A situação da variante não pode ser nula.")

        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "ProductVariantUpdate":
        if not self.model_fields_set:
            raise ValueError("Informe pelo menos um campo para atualizar.")

        return self


class ProductVariantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    sku: str
    size: str | None
    size_system: SizeSystem | None
    color: str | None
    model: str | None
    price: Decimal | None
    cost_price: Decimal | None
    barcode: str | None
    fulfillment_mode: FulfillmentMode
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    alt_text: str
    sort_order: int
    is_primary: bool
    media_type: str
    size_bytes: int
    sha256: str



class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int | None
    brand_id: int | None
    name: str
    description: str | None
    # Legacy free-text value; does not replace the normalized relationship.
    brand: str | None
    brand_entity: BrandReference | None
    base_price: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime
    variants: list[ProductVariantResponse]
    images: list[ProductImageResponse] = Field(default_factory=list)


class ProductImageUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alt_text: str | None = Field(default=None, max_length=255)
    sort_order: int | None = Field(default=None, ge=0)
    is_primary: bool | None = None
