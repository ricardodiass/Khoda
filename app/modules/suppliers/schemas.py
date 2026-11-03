from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)


class SupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=180)
    document_number: str | None = Field(default=None, max_length=20)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    website: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=2000)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=2)
    postal_code: str | None = Field(default=None, max_length=9)
    default_lead_time_days: int | None = Field(default=None, ge=0)
    notes: str | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("O nome do fornecedor é obrigatório.")

        return normalized

    @field_validator("document_number")
    @classmethod
    def normalize_document_number(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        normalized = "".join(
            character for character in value if character.isalnum()
        )

        if not normalized:
            return None

        if len(normalized) > 20:
            raise ValueError("Documento inválido.")

        return normalized.upper()

    @field_validator("state")
    @classmethod
    def normalize_state(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip().upper()

        if len(normalized) != 2 or not normalized.isalpha():
            raise ValueError("Informe uma sigla de estado com duas letras.")

        return normalized


class SupplierUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=180)
    document_number: str | None = Field(default=None, max_length=20)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    website: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=2000)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=2)
    postal_code: str | None = Field(default=None, max_length=9)
    default_lead_time_days: int | None = Field(default=None, ge=0)
    notes: str | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("O nome do fornecedor não pode ser nulo.")

        normalized = value.strip()

        if not normalized:
            raise ValueError("O nome do fornecedor é obrigatório.")

        return normalized

    @field_validator("document_number")
    @classmethod
    def normalize_document_number(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        normalized = "".join(
            character for character in value if character.isalnum()
        )

        if not normalized:
            return None

        if len(normalized) > 20:
            raise ValueError("Documento inválido.")

        return normalized.upper()

    @field_validator("state")
    @classmethod
    def normalize_state(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip().upper()

        if len(normalized) != 2 or not normalized.isalpha():
            raise ValueError("Informe uma sigla de estado com duas letras.")

        return normalized

    @field_validator("is_active")
    @classmethod
    def active_status_cannot_be_null(cls, value: bool | None) -> bool:
        if value is None:
            raise ValueError("A situação do fornecedor não pode ser nula.")

        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "SupplierUpdate":
        if not self.model_fields_set:
            raise ValueError(
                "Informe pelo menos um campo para atualizar."
            )

        return self


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    document_number: str | None
    email: EmailStr | None
    phone: str | None
    website: str | None
    address: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    default_lead_time_days: int | None
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
