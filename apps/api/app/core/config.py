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

    # CORS for the web app (comma-separated in env if overridden).
    cors_origins: str = "http://localhost:3000"

    # Object storage — S3-compatible abstraction (ADR-0004). Local
    # filesystem storage is used for development; set
    # STORAGE_BACKEND=s3 (with S3_* values) for S3/R2/MinIO in production.
    storage_backend: str = "local"
    storage_local_root: str = "storage-data"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_access_key_id: str = "renderly_minio_user"
    s3_secret_access_key: str = "renderly_dev_password"
    s3_bucket: str = "renderly-assets"

    # Model upload limits (validated server-side; client checks are cosmetic).
    model_max_size_bytes: int = 100 * 1024 * 1024  # 100 MiB
    # When true, Celery tasks run in-process (used by tests/no-broker dev).
    celery_task_always_eager: bool = False

    # Blender rendering (Stage 4). The binary/script paths are used inside
    # the dedicated blender-worker image; host dev may point them at a
    # local Blender install. Render subprocesses get a scrubbed env.
    blender_binary: str = "blender"
    blender_script_path: str = "workers/blender/render.py"
    render_work_root: str = ""  # empty = system temp dir
    render_timeout_seconds: int = 600
    render_max_attempts: int = 2
    render_max_pixels: int = 16_777_216  # 4096x4096 hard cap (backend-validated)

    # Development stub user. Real authentication arrives in Stage 7
    # (see docs/adr/0003-auth-deferred-user-ownership.md). This value is
    # only used to seed/check the local dev user in later stages.
    dev_stub_user_email: str = "dev@renderly.local"


@lru_cache
def get_settings() -> Settings:
    return Settings()
