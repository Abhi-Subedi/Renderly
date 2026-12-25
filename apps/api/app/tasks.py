"""Celery tasks for the regular-Python worker.

Stage 2: `process_model` extracts GLB/GLTF metadata (bounding box,
dimensions, counts) from stored bytes. It runs in the regular Python
environment and reads files through the storage abstraction — Blender
is not involved (ADR-0002; Blender arrives in Stage 4 as a subprocess).
"""

import asyncio
import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.model_processing import ModelValidationError, extract_metadata
from app.storage import get_storage
from app.worker import celery_app

logger = logging.getLogger(__name__)


async def process_model_async(
    model_id: UUID, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from app.models.model_asset import ModelAsset

    async with sessionmaker() as session:
        asset = await session.get(ModelAsset, model_id)
        if asset is None:
            logger.warning("process_model: model %s not found (deleted?)", model_id)
            return
        try:
            data = get_storage().read_bytes(asset.storage_key)
            meta = extract_metadata(data, asset.format)
        except Exception as exc:  # validation or storage failure → failed state
            logger.exception("Processing failed for model %s", model_id)
            asset.status = "failed"
            asset.error_message = str(exc)[:1000]
        else:
            asset.status = "ready"
            asset.mesh_count = meta.mesh_count
            asset.primitive_count = meta.primitive_count
            asset.material_count = meta.material_count
            asset.texture_count = meta.texture_count
            asset.node_count = meta.node_count
            asset.bounding_box_min = meta.bounding_box_min
            asset.bounding_box_max = meta.bounding_box_max
            asset.dimensions = meta.dimensions
            asset.error_message = None
        await session.commit()


@celery_app.task(name="app.tasks.process_model")
def process_model(model_id: str) -> str:
    # Fresh engine per task run: Celery creates a new event loop per task
    # (asyncio.run), and a cached async engine/pool is bound to the loop
    # that created it ("attached to a different loop" on reuse).
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.config import get_settings

    async def run() -> None:
        engine = create_async_engine(get_settings().database_url)
        maker: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=engine, expire_on_commit=False
        )
        try:
            await process_model_async(UUID(model_id), maker)
        except Exception:
            logger.exception("process_model failed unexpectedly for %s", model_id)
            try:
                from app.models.model_asset import ModelAsset

                async with maker() as session:
                    asset = await session.get(ModelAsset, UUID(model_id))
                    if asset is not None and asset.status == "processing":
                        asset.status = "failed"
                        asset.error_message = "Processing failed unexpectedly (see worker logs)."
                        await session.commit()
            except Exception:  # noqa: BLE001 — best-effort status update
                logger.exception("Could not mark model %s as failed", model_id)
        finally:
            await engine.dispose()

    asyncio.run(run())
    return "processed"


@celery_app.task(name="app.tasks.ping")
def ping() -> str:
    return "pong"


# Kept for import-time validation errors surfaced to the upload endpoint.
__all__ = ["ping", "process_model", "process_model_async", "ModelValidationError"]
