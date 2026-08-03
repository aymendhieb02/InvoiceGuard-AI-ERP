from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InvoiceGuard AI ERP"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    max_upload_size_mb: int = Field(default=20, gt=0)
    financial_tolerance: float = Field(default=0.02, ge=0)
    data_dir: Path = Path("data")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
