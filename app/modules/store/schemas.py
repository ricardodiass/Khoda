from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StoreSettingsCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    store_name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    logo_path: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=254)
    contact_phone: str | None = Field(default=None, max_length=30)
    currency: str = Field(default="BRL", pattern=r"^[A-Z]{3}$")


class StoreSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    store_name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    logo_path: str | None = Field(default=None, max_length=500)
    contact_email: str | None = Field(default=None, max_length=254)
    contact_phone: str | None = Field(default=None, max_length=30)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")

    @field_validator("store_name", "currency")
    @classmethod
    def required_fields_cannot_be_null(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Este campo não pode ser nulo.")

        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("Informe pelo menos um campo para atualizar.")

        return self


class StoreSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_name: str
    description: str | None
    logo_path: str | None
    contact_email: str | None
    contact_phone: str | None
    currency: str
    created_at: datetime
    updated_at: datetime
