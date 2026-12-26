"""Preset library endpoints (Stage 5 + v0 custom presets)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db_session
from app.models.user import User
from app.models.user_preset import UserPreset
from app.schemas.render import PresetResponse, UserPresetCreate
from app.services.presets import get_preset, list_presets

router = APIRouter(tags=["presets"])


def _custom_to_preset(row: UserPreset) -> dict:
    config = row.config or {}
    bg = config.get("background") or {}
    if bg.get("type") == "gradient":
        grad_from, grad_to = bg.get("gradient_from", "#27272a"), bg.get("gradient_to", "#09090b")
        thumb_bg = grad_from
    elif bg.get("type") == "image":
        grad_from = grad_to = thumb_bg = "#18181b"
    else:
        grad_from = grad_to = thumb_bg = bg.get("color", "#18181b")
    config = {**config, "preset_id": str(row.id), "preset_version": "custom-1"}
    return {
        "id": str(row.id),
        "name": row.name,
        "description": "Your saved preset.",
        "category": "Custom",
        "version": "custom-1",
        "source": "custom",
        "thumbnail": {
            "icon": "bookmark",
            "background_color": thumb_bg,
            "gradient_from": grad_from,
            "gradient_to": grad_to,
        },
        "config": config,
    }


@router.get("", response_model=list[PresetResponse])
async def list_preset_library(
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> list[dict]:
    presets = list_presets()
    result = await db.execute(
        select(UserPreset).where(UserPreset.user_id == user.id).order_by(UserPreset.created_at)
    )
    presets.extend(_custom_to_preset(row) for row in result.scalars().all())
    return presets


@router.post("/custom", response_model=PresetResponse, status_code=status.HTTP_201_CREATED)
async def create_custom_preset(
    payload: UserPresetCreate,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> dict:
    from app.api.v1.render_jobs import _validate_render_limits

    _validate_render_limits(payload.config)
    config = payload.config.model_dump(mode="json")
    row = UserPreset(user_id=user.id, name=payload.name, config=config)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _custom_to_preset(row)


@router.delete("/custom/{preset_uuid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_custom_preset(
    preset_uuid: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> Response:
    row = await db.get(UserPreset, preset_uuid)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
    await db.delete(row)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{preset_id}", response_model=PresetResponse)
async def get_preset_by_id(
    preset_id: str,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> dict:
    # Custom presets are addressed by UUID; built-ins by slug.
    try:
        custom_id = UUID(preset_id)
    except ValueError:
        custom_id = None
    if custom_id is not None:
        row = await db.get(UserPreset, custom_id)
        if row is not None and row.user_id == user.id:
            return _custom_to_preset(row)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
    preset = get_preset(preset_id)
    if preset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
    return preset
