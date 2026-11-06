from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Khoda"
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    database_url: str

    ai_provider: Literal["disabled", "ollama"] = "disabled"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:2b"
    ollama_timeout_seconds: float = Field(default=120.0, gt=0, le=600)
    ollama_num_ctx: int = Field(default=4096, ge=1024, le=32768)
    ollama_keep_alive: str = "30m"
    ollama_num_predict: int = Field(default=1024, ge=64, le=2048)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
