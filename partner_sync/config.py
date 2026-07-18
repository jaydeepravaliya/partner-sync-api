from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration, overridable via environment variables or a .env file.

    Defaults are tuned for zero-setup local development: SQLite for the
    platform DB, a local file for the mock legacy ERP, and localhost Redis
    for Celery. docker-compose.yml overrides these for the fuller stack.
    """

    database_url: str = "sqlite+aiosqlite:///./data/partner_sync.db"
    legacy_db_path: str = "./data/legacy_erp.db"

    jwt_secret: str = "dev-secret-change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    cors_allow_origins: list[str] = ["*"]

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
