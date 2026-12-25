"""Application settings.

All configuration comes from environment variables (see `.env.example`).
Never hard-code secrets here. `get_settings()` is cached so the environment
is parsed once per process.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    app_name: str = "Renderly API"
    log_level: str = "INFO"

    # Database / broker (overridden by docker-compose.yml inside containers)
    database_url: str = "postgresql+asyncpg://renderly:renderly_dev_password@localhost:5432/renderly"
    redis_url: str = "redis://localhost:6379/0"

    # Object storage — S3-compatible. MinIO locally, AWS S3 / R2 in production.
    s3_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_access_key_id: str = "renderly_minio_user"
    s3_secret_access_key: str = "renderly_dev_password"
    s3_bucket: str = "renderly-assets"

    # Development stub user. Real authentication arrives in Stage 7
    # (see docs/adr/0003-auth-deferred-user-ownership.md). This value is
    # only used to seed/check the local dev user in later stages.
    dev_stub_user_email: str = "dev@renderly.local"


@lru_cache
def get_settings() -> Settings:
    return Settings()
