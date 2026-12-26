"""Model upload/view/download endpoints (Stage 2).

Validation layers (all server-side):
1. Extension allow-list (.glb/.gltf).
2. Streaming size limit (settings.model_max_size_bytes) while hashing.
3. Real content validation via the processing parser (magic bytes /
   JSON structure, no external resources, at least one mesh).

Processing (metadata extraction) then runs in Celery; the asset starts
as `processing` and becomes `ready`/`failed`. Ownership: every access
is scoped to the stub user (real auth in Stage 7) and returns 404 —
never 403 — for other users' assets.
"""

import hashlib
import logging
import os
import tempfile
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_current_user
from app.api.v1.projects import get_owned_project
from app.api.v1.schemas import ModelResponse
from app.core.config import get_settings
from app.db.session import get_db_session, get_sessionmaker_dep
from app.models.model_asset import ModelAsset
from app.models.user import User
from app.schemas.scene import PreparedScene, SceneConfig, default_scene_config
from app.services.model_processing import ModelValidationError, extract_metadata
from app.services.scene_preparation import prepare_scene
from app.storage import get_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["models"])

_ALLOWED_EXTENSIONS = {".glb": "glb", ".gltf": "gltf"}
_CONTENT_TYPES = {"glb": "model/gltf-binary", "gltf": "model/gltf+json"}
_CHUNK = 1024 * 1024


async def get_owned_model(db: AsyncSession, model_id: UUID, user: User) -> ModelAsset:
    asset = await db.get(ModelAsset, model_id)
    if asset is None or asset.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found")
    return asset


async def _enqueue_processing(
    model_id: UUID, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    settings = get_settings()
    if settings.celery_task_always_eager:
        # Tests / no-broker dev: run the same code path in-process.
        from app.tasks import process_model_async

        await process_model_async(model_id, sessionmaker)
        return
    from app.tasks import process_model

    process_model.delay(str(model_id))


@router.post("", response_model=ModelResponse, status_code=status.HTTP_201_CREATED)
async def upload_model(
    project_id: UUID = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db_session),
    sessionmaker: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker_dep),
    user: User = Depends(get_current_user),
) -> ModelAsset:
    settings = get_settings()
    project = await get_owned_project(db, project_id, user)

    filename = Path(file.filename or "").name
    fmt = _ALLOWED_EXTENSIONS.get(Path(filename).suffix.lower())
    if fmt is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unsupported file type. Upload a .glb or .gltf file.",
        )

    # Stream to a temp file with size limit + hashing (never fully in RAM
    # for the write phase; validation below reads it back for parsing).
    fd, tmp_path = tempfile.mkstemp(suffix=f".{fmt}")
    os.close(fd)  # close now: an open handle blocks unlink on Windows
    size = 0
    hasher = hashlib.sha256()
    try:
        with open(tmp_path, "wb") as out:
            while chunk := await file.read(_CHUNK):
                size += len(chunk)
                if size > settings.model_max_size_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=(
                            f"File exceeds the "
                            f"{settings.model_max_size_bytes // (1024 * 1024)} MiB size limit."
                        ),
                    )
                hasher.update(chunk)
                out.write(chunk)
        if size == 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="File is empty."
            )

        try:
            extract_metadata(Path(tmp_path).read_bytes(), fmt)
        except ModelValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc

        storage_key = f"models/{uuid4()}.{fmt}"
        content_type = _CONTENT_TYPES[fmt]
        get_storage(settings).save_file(tmp_path, storage_key, content_type)

        asset = ModelAsset(
            project_id=project.id,
            user_id=user.id,
            original_filename=filename[:255],
            format=fmt,
            content_type=content_type,
            size_bytes=size,
            sha256=hasher.hexdigest(),
            storage_key=storage_key,
            status="processing",
        )
        db.add(asset)
        await db.commit()
        await db.refresh(asset)
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    await _enqueue_processing(asset.id, sessionmaker)
    await db.refresh(asset)
    return asset


@router.get("/{model_id}", response_model=ModelResponse)
async def get_model(
    model_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> ModelAsset:
    return await get_owned_model(db, model_id, user)


@router.get("/{model_id}/content")
async def get_model_content(
    model_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> Response:
    asset = await get_owned_model(db, model_id, user)
    try:
        data = get_storage().read_bytes(asset.storage_key)
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Model file is missing from storage."
        ) from None
    return Response(
        content=data,
        media_type=asset.content_type,
        headers={"Content-Disposition": f'inline; filename="{asset.original_filename}"'},
    )


@router.get("/{model_id}/scene", response_model=PreparedScene)
async def get_model_scene(
    model_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> PreparedScene:
    """Prepared scene for the saved config (or defaults). Read-only."""
    asset = await get_owned_model(db, model_id, user)
    config = SceneConfig(**asset.scene_config) if asset.scene_config else default_scene_config()
    try:
        return prepare_scene(asset.id, asset.bounding_box_min, asset.bounding_box_max, config)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/{model_id}/scene-preparation", response_model=PreparedScene)
async def save_model_scene(
    model_id: UUID,
    config: SceneConfig,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> PreparedScene:
    """Validate + persist a SceneConfig and its prepared scene (Stage 3)."""
    asset = await get_owned_model(db, model_id, user)
    try:
        prepared = prepare_scene(asset.id, asset.bounding_box_min, asset.bounding_box_max, config)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    asset.scene_config = config.model_dump(mode="json")
    asset.prepared_scene = prepared.model_dump(mode="json")
    await db.commit()
    return prepared


@router.get("/{model_id}/camera-recommendations")
async def get_camera_recommendations(
    model_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> dict:
    """Deterministic camera-angle recommendations from model proportions."""
    from app.services.camera_intelligence import recommend_cameras

    asset = await get_owned_model(db, model_id, user)
    if asset.bounding_box_min is None or asset.bounding_box_max is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Model has no bounding box yet (processing not finished).",
        )
    return recommend_cameras(asset.bounding_box_min, asset.bounding_box_max)


@router.delete("/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(
    model_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> Response:
    asset = await get_owned_model(db, model_id, user)
    try:
        get_storage().delete(asset.storage_key)
    except Exception:  # noqa: BLE001 — storage cleanup must not block row deletion
        logger.exception("Failed to delete stored file for model %s", asset.id)
    await db.delete(asset)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
