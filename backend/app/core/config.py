from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime application settings loaded from environment variables."""

    app_name: str = "PipeMerge"
    environment: str = "development"
    api_prefix: str = "/api"

    frontend_url: str = "http://localhost:5173"
    app_base_url: str = "http://localhost:8000"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/pipemerge"
    redis_url: str = "redis://localhost:6379/0"

    secret_key: str = Field(default="replace-this-secret-with-32-chars", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    fernet_key: str = Field(
        default="_m7Vf8uD8xL_6qz8P5gM9A3lS8wF6QnT2dR4hJ1kV0U=",
        description="Fernet key for encrypting OAuth tokens.",
    )

    pipedrive_client_id: str = ""
    pipedrive_client_secret: str = ""
    pipedrive_redirect_uri: str = "http://localhost:8000/api/auth/pipedrive/callback"
    pipedrive_api_base: str = "https://api.pipedrive.com/v1"

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/gmail/callback"

    lemon_squeezy_api_key: str = ""
    lemon_squeezy_store_id: str = ""
    lemon_squeezy_webhook_secret: str = ""
    lemon_squeezy_variant_id_power: str = ""
    lemon_squeezy_variant_id_enterprise: str = ""

    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


settings = get_settings()
