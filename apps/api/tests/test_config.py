"""Settings are environment-driven and carry safe local-dev defaults."""

from app.core.config import Settings


def test_settings_defaults_are_local_dev_safe():
    settings = Settings(_env_file=None)
    assert settings.s3_bucket == "renderly-assets"
    assert settings.database_url.startswith("postgresql+asyncpg://")
    assert settings.redis_url.startswith("redis://")
    assert settings.dev_stub_user_email == "dev@renderly.local"
