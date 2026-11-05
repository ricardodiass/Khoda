from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MovementType = Literal[
    "IN",
    "OUT",
    "ADJUSTMENT_IN",
    "ADJUSTMENT_OUT",
    "RETURN",
]


class InventoryProductSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str


class InventoryVariantSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    size: str | None
    color: str | None
    fulfillment_mode: Literal["OWN_STOCK", "SUPPLIER_DIRECT"]
    product: InventoryProductSummary


class InventoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    variant_id: int
    quantity_on_hand: int
    quantity_reserved: int
    quantity_available: int
    minimum_quantity: int
    updated_at: datetime
    variant: InventoryVariantSummary

    @property
    def is_low_stock(self) -> bool:
        return self.quantity_available <= self.minimum_quantity


class InventoryMovementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    movement_type: MovementType
    quantity: int = Field(gt=0, le=1000000)
    reason: str | None = Field(default=None, max_length=1000)
    reference_type: str | None = Field(default=None, max_length=50)
    reference_id: int | None = Field(default=None, gt=0)

    @field_validator("reason", "reference_type")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_reference(self) -> "InventoryMovementCreate":
        if (self.reference_type is None) != (self.reference_id is None):
            raise ValueError("Informe o tipo e o identificador da referência juntos.")

        if self.movement_type.startswith("ADJUSTMENT") and not self.reason:
            raise ValueError("Informe o motivo da movimentação de ajuste.")

        return self


class InventoryMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    variant_id: int
    movement_type: MovementType
    quantity: int
    created_by_user_id: int | None
    reason: str | None
    reference_type: str | None
    reference_id: int | None
    created_at: datetime
    variant: InventoryVariantSummary


class InventoryMinimumUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minimum_quantity: int = Field(ge=0, le=1000000)


class InventorySummaryResponse(BaseModel):
    total_variants: int
    total_quantity_on_hand: int
    total_quantity_reserved: int
    total_quantity_available: int
    low_stock_variants: int
    out_of_stock_variants: int
