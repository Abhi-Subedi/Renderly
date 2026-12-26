"""Background library + user-uploaded backgrounds (v0 Module F).

Backdrops (visual) and HDRI environments (illumination/reflections) are
distinct kinds and are never conflated: applying a backdrop sets
`background.type="image"`; applying an HDRI sets
`environment.hdri_id` for the world environment in Blender.
"""

import logging
import struct
import tempfile
from pathlib import Path
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.ai import get_owned_background
from app.api.v1.models import get_owned_model
from app.db.session import get_db_session
from app.models.ai_background import AIBackground
from app.models.user import User
from app.schemas.ai import BackgroundResponse
from app.schemas.backgrounds import LibraryEntryResponse, MaterializeRequest
from app.services.background_library import (
    get_library_entry,
    list_library_entries,
    render_library_png,
)
from app.storage import get_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["backgrounds"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def _detect_format(data: bytes) -> str | None:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _image_dimensions(data: bytes, fmt: str) -> tuple[int | None, int | None]:
    try:
        if fmt == "png" and len(data) >= 24:
            return struct.unpack(">II", data[16:24])
        if fmt == "webp" and len(data) >= 30 and data[12:16] == b"VP8X":
            w = int.from_bytes(data[24:27], "little") + 1
            h = int.from_bytes(data[27:30], "little") + 1
            return w, h
        if fmt == "jpeg":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC2):
                    h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                    return w, h
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD9:
                    i += 2
                    continue
                seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
                i += 2 + seg_len
    except Exception:  # noqa: BLE001
        return None, None
    return None, None


@router.get("/library", response_model=list[LibraryEntryResponse])
async def list_library() -> list[dict]:
    return list_library_entries()


@router.get("/library/{entry_id}/content")
async def get_library_content(entry_id: str) -> Response:
    data = render_library_png(entry_id)
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Library background not found"
        )
    return Response(
        content=data,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.post(
    "/library/{entry_id}/materialize",
    response_model=BackgroundResponse,
    status_code=status.HTTP_201_CREATED,
)
async def materialize_library_entry(
    entry_id: str,
    payload: MaterializeRequest | None = None,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> AIBackground:
    entry = get_library_entry(entry_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Library background not found"
        )
    model_id = payload.model_id if payload else None
    if model_id is not None:
        await get_owned_model(db, model_id, user)

    bg = AIBackground(
        user_id=user.id,
        model_id=model_id,
        prompt=f"Library: {entry['name']}",
        provider="library",
        kind=entry["kind"],
        status="processing",
    )
    db.add(bg)
    await db.flush()
    data = render_library_png(entry_id)
    assert data is not None
    key = f"backgrounds/{bg.id}.png"
    with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        get_storage().save_file(tmp_path, key, "image/png")
    finally:
        Path(tmp_path).unlink(missing_ok=True)
    bg.storage_key = key
    bg.status = "completed"
    bg.width = entry["width"]
    bg.height = entry["height"]
    await db.commit()
    await db.refresh(bg)
    return bg


@router.get("", response_model=list[BackgroundResponse])
async def list_my_backgrounds(
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> list[AIBackground]:
    result = await db.execute(
        select(AIBackground)
        .where(AIBackground.user_id == user.id)
        .order_by(AIBackground.created_at.desc())
        .limit(50)
    )
    return list(result.scalars().all())


@router.post("/upload", response_model=BackgroundResponse, status_code=status.HTTP_201_CREATED)
async def upload_background(
    file: UploadFile = File(...),
    model_id: UUID | None = Form(default=None),
    kind: str = Form(default="backdrop"),
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> AIBackground:
    if kind not in ("backdrop", "hdri"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="kind must be 'backdrop' or 'hdri'.",
        )
    if model_id is not None:
        await get_owned_model(db, model_id, user)

    tmp = tempfile.NamedTemporaryFile(delete=False)
    tmp.close()
    size = 0
    try:
        with open(tmp.name, "wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Background image exceeds the 10 MiB limit.",
                    )
                out.write(chunk)
        if size == 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="File is empty."
            )
        data = Path(tmp.name).read_bytes()
        fmt = _detect_format(data)
        if fmt is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Unsupported image. Upload a PNG, JPEG, or WebP file.",
            )
        width, height = _image_dimensions(data, fmt)

        bg = AIBackground(
            user_id=user.id,
            model_id=model_id,
            prompt=f"Uploaded: {Path(file.filename or 'background').name}",
            provider="upload",
            kind=kind,
            status="processing",
            width=width,
            height=height,
        )
        db.add(bg)
        await db.flush()
        key = f"backgrounds/{bg.id}.{fmt if fmt != 'jpeg' else 'jpg'}"
        get_storage().save_file(tmp.name, key, file.content_type or f"image/{fmt}")
        bg.storage_key = key
        bg.status = "completed"
        await db.commit()
        await db.refresh(bg)
        return bg
    except HTTPException:
        await db.rollback()
        raise
    finally:
        Path(tmp.name).unlink(missing_ok=True)


@router.delete("/{background_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_background(
    background_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> Response:
    bg = await get_owned_background(db, background_id, user)
    if bg.storage_key:
        try:
            get_storage().delete(bg.storage_key)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to delete background file %s", bg.storage_key)
    await db.delete(bg)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
