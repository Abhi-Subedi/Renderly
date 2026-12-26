"""Preset library endpoints (Stage 5). Data-driven, versioned."""

from fastapi import APIRouter, HTTPException, status

from app.schemas.render import PresetResponse
from app.services.presets import get_preset, list_presets

router = APIRouter(tags=["presets"])


@router.get("", response_model=list[PresetResponse])
async def list_preset_library() -> list[dict]:
    return list_presets()


@router.get("/{preset_id}", response_model=PresetResponse)
async def get_preset_by_id(preset_id: str) -> dict:
    preset = get_preset(preset_id)
    if preset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
    return preset
