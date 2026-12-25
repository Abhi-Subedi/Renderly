"""Health probes.

* `GET /health`       — aggregate application + dependency health.
  Returns app name and per-dependency status only (no URLs or secrets).
* `GET /health/live`  — process is up. Never checks dependencies.
* `GET /health/ready` — process can serve traffic: database and Redis
  both answer. Returns HTTP 503 (with per-check detail) otherwise.
"""

import logging

from fastapi import APIRouter, Response, status
from redis.asyncio import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_sessionmaker

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


async def check_database() -> bool:
    try:
        async with get_sessionmaker()() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 — probe must report, not crash
        logger.exception("Database health check failed")
        return False


async def check_redis() -> bool:
    client = Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
    try:
        return bool(await client.ping())
    except Exception:  # noqa: BLE001
        logger.exception("Redis health check failed")
        return False
    finally:
        await client.aclose()


async def _dependency_checks() -> tuple[bool, bool]:
    return await check_database(), await check_redis()


@router.get("")
async def health(response: Response) -> dict[str, object]:
    """Aggregate health: `GET /api/v1/health` (200 ok / 503 degraded)."""
    database_ok, redis_ok = await _dependency_checks()
    healthy = database_ok and redis_ok
    body: dict[str, object] = {
        "status": "ok" if healthy else "degraded",
        "app": get_settings().app_name,
        "checks": {
            "database": "ok" if database_ok else "failed",
            "redis": "ok" if redis_ok else "failed",
        },
    }
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return body


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(response: Response) -> dict[str, object]:
    database_ok, redis_ok = await _dependency_checks()
    body: dict[str, object] = {
        "status": "ready" if (database_ok and redis_ok) else "unavailable",
        "checks": {
            "database": "ok" if database_ok else "failed",
            "redis": "ok" if redis_ok else "failed",
        },
    }
    if not (database_ok and redis_ok):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return body
