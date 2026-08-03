from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "InvoiceGuard AI ERP"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    max_upload_size_mb: int = Field(default=20, gt=0)
    financial_tolerance: float = Field(default=0.02, ge=0)
    data_dir: Path = Path("data")
    vision_provider: str = "mock"
    vision_base_url: str = "http://127.0.0.1:8001/v1"
    vision_api_key: SecretStr | None = None
    vision_model: str = "Qwen/Qwen2.5-VL-7B-Instruct"
    vision_timeout_seconds: float = Field(default=120, gt=0)
    vision_max_tokens: int = Field(default=4096, gt=0)
    max_pdf_pages: int = Field(default=8, gt=0)
    pdf_render_scale: float = Field(default=2.0, gt=0)
    log_level: str = "INFO"
    json_logs: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
