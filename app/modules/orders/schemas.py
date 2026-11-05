from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

OrderStatus = Literal[
    "PENDING",
    "CONFIRMED",
    "PROCESSING",
    "SHIPPED",
    "DELIVERED",
    "CANCELLED",
]

PaymentStatus = Literal["PENDING", "PAID", "FAILED", "REFUNDED"]

AddressType = Literal["SHIPPING", "BILLING"]

FulfillmentMode = Literal["OWN_STOCK", "SUPPLIER_DIRECT"]


class OrderItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=1000000)


class OrderAddressCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address_type: AddressType
    recipient_name: str = Field(min_length=1, max_length=180)
    postal_code: str = Field(min_length=1, max_length=9)
    street: str = Field(min_length=1, max_length=180)
    number: str = Field(min_length=1, max_length=30)
    complement: str | None = Field(default=None, max_length=120)
    neighborhood: str = Field(min_length=1, max_length=120)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=2, max_length=2)
    country: str = Field(default="BR", min_length=2, max_length=2)

    @field_validator(
        "recipient_name",
        "postal_code",
        "street",
        "number",
        "neighborhood",
        "city",
        mode="before",
    )
    @classmethod
    def normalize_required_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value

        normalized = value.strip()

        if not normalized:
            raise ValueError("Este campo é obrigatório.")

        return normalized

    @field_validator("complement", mode="before")
    @classmethod
    def normalize_complement(cls, value: object) -> object:
        if value is None or not isinstance(value, str):
            return value

        normalized = value.strip()
        return normalized or None

    @field_validator("state", "country", mode="before")
    @classmethod
    def normalize_country_codes(cls, value: object) -> object:
        if not isinstance(value, str):
            return value

        normalized = value.strip().upper()

        if len(normalized) != 2:
            raise ValueError("Informe exatamente duas letras.")

        return normalized


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = Field(default=None, gt=0)
    items: list[OrderItemCreate] = Field(min_length=1)
    addresses: list[OrderAddressCreate] = Field(default_factory=list)
    discount_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        max_digits=12,
        decimal_places=2,
    )
    shipping_amount: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        max_digits=12,
        decimal_places=2,
    )
    notes: str | None = None

    @field_validator("notes")
    @classmethod
    def normalize_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_order(self) -> "OrderCreate":
        address_types = [address.address_type for address in self.addresses]

        if len(address_types) != len(set(address_types)):
            raise ValueError("Não é permitido repetir o tipo de endereço.")

        return self


class OrderStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
    reason: str | None = Field(default=None, max_length=2000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    variant_id: int | None
    fulfillment_mode_snapshot: FulfillmentMode
    product_name_snapshot: str
    sku_snapshot: str
    size_snapshot: str | None
    color_snapshot: str | None
    unit_price: Decimal
    unit_cost: Decimal | None
    quantity: int
    subtotal: Decimal


class OrderAddressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    address_type: AddressType
    recipient_name: str
    postal_code: str
    street: str
    number: str
    complement: str | None
    neighborhood: str
    city: str
    state: str
    country: str


class OrderStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    previous_status: OrderStatus | None
    new_status: OrderStatus
    reason: str | None
    changed_by_user_id: int | None
    created_at: datetime


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int | None
    order_number: str
    status: OrderStatus
    payment_status: PaymentStatus
    subtotal: Decimal
    discount_amount: Decimal
    shipping_amount: Decimal
    total_amount: Decimal
    currency: str
    notes: str | None
    created_by_user_id: int | None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse]
    addresses: list[OrderAddressResponse]
    status_history: list[OrderStatusHistoryResponse]
