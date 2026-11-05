from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)


class CustomerAddressCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    postal_code: str = Field(min_length=1, max_length=9)
    street: str = Field(min_length=1, max_length=180)
    number: str = Field(min_length=1, max_length=30)
    complement: str | None = Field(default=None, max_length=120)
    neighborhood: str = Field(min_length=1, max_length=120)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=2, max_length=2)
    country: str = Field(default="BR", min_length=2, max_length=2)
    is_default: bool = False

    @field_validator(
        "postal_code",
        "street",
        "number",
        "neighborhood",
        "city",
        mode="before",
    )
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Este campo é obrigatório.")

        return normalized

    @field_validator("complement", mode="before")
    @classmethod
    def normalize_complement(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None

    @field_validator("state", "country", mode="before")
    @classmethod
    def normalize_country_codes(cls, value: str) -> str:
        normalized = value.strip().upper()

        if len(normalized) != 2:
            raise ValueError("Informe exatamente duas letras.")

        return normalized


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    document_number: str | None = Field(default=None, max_length=20)
    addresses: list[CustomerAddressCreate] = Field(default_factory=list)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("O nome do cliente é obrigatório.")

        return normalized

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None

        return str(value).strip().lower()

    @field_validator("phone", "document_number", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class CustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    document_number: str | None = Field(default=None, max_length=20)
    is_active: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("O nome não pode ser nulo.")

        normalized = value.strip()

        if not normalized:
            raise ValueError("O nome do cliente é obrigatório.")

        return normalized

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None

        return str(value).strip().lower()

    @field_validator("phone", "document_number", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None

    @field_validator("is_active")
    @classmethod
    def validate_active_status(cls, value: bool | None) -> bool:
        if value is None:
            raise ValueError("A situação do cliente não pode ser nula.")

        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "CustomerUpdate":
        if not self.model_fields_set:
            raise ValueError("Informe pelo menos um campo para atualizar.")

        return self


class CustomerAddressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    postal_code: str
    street: str
    number: str
    complement: str | None
    neighborhood: str
    city: str
    state: str
    country: str
    is_default: bool
    created_at: datetime


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None
    phone: str | None
    document_number: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    addresses: list[CustomerAddressResponse]
