import re
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Khoda"
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    database_url: str
    csrf_secret_key: SecretStr | None = None
    m2m_pepper_keys: dict[str, SecretStr] | None = None
    m2m_current_pepper_version: str | None = None

    ai_provider: Literal["disabled", "ollama"] = "disabled"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:2b"
    ollama_timeout_seconds: float = Field(default=120.0, gt=0, le=600)
    ollama_num_ctx: int = Field(default=4096, ge=1024, le=32768)
    ollama_keep_alive: str = "30m"
    ollama_num_predict: int = Field(default=1024, ge=64, le=2048)

    @field_validator("m2m_pepper_keys", mode="before")
    @classmethod
    def parse_pepper_keys(cls, value: object) -> object:
        if value in (None, ""):
            return None
        return value

    @field_validator("m2m_pepper_keys")
    @classmethod
    def validate_pepper_keys(
        cls, value: dict[str, SecretStr] | None
    ) -> dict[str, SecretStr] | None:
        if value is None:
            return None
        for version, secret in value.items():
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", version):
                raise ValueError(
                    "M2M pepper versions must be canonical lowercase identifiers"
                )
            raw = secret.get_secret_value()
            if not re.fullmatch(r"[0-9a-fA-F]{64}", raw):
                raise ValueError(
                    f"M2M pepper {version!r} must be 64 hexadecimal characters"
                )
        return value

    @field_validator("m2m_current_pepper_version")
    @classmethod
    def validate_current_pepper_version(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", value):
            raise ValueError(
                "M2M_CURRENT_PEPPER_VERSION must be a canonical lowercase identifier"
            )
        return value

    @model_validator(mode="after")
    def validate_m2m_pepper_configuration(self) -> "Settings":
        if self.m2m_pepper_keys:
            if not self.m2m_current_pepper_version or not re.fullmatch(
                r"[a-z0-9][a-z0-9_-]{0,31}", self.m2m_current_pepper_version
            ):
                raise ValueError(
                    "M2M_CURRENT_PEPPER_VERSION must be a canonical lowercase "
                    "version when M2M_PEPPER_KEYS is configured"
                )
            if self.m2m_current_pepper_version not in self.m2m_pepper_keys:
                raise ValueError(
                    "M2M_CURRENT_PEPPER_VERSION must exist in M2M_PEPPER_KEYS"
                )
            csrf_key = (
                self.csrf_secret_key.get_secret_value()
                if self.csrf_secret_key
                else None
            )
            if csrf_key and any(
                key.get_secret_value() == csrf_key
                for key in self.m2m_pepper_keys.values()
            ):
                raise ValueError("M2M pepper keys must differ from CSRF_SECRET_KEY")
        elif self.m2m_current_pepper_version:
            raise ValueError(
                "M2M_PEPPER_KEYS is required with a current pepper version"
            )
        if self.environment == "production" and not self.m2m_pepper_keys:
            raise ValueError(
                "M2M_PEPPER_KEYS and M2M_CURRENT_PEPPER_VERSION are both "
                "required in production"
            )
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
