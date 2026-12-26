"""AI endpoints (Stage 6): scene assistant + background generation.

Credentials never leave the backend. The assistant only *proposes* a
validated config (user approves in the UI); backgrounds are stored
objects applied as backdrops behind the real render.
"""

import asyncio
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.models import get_owned_model
from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.ai_background import AIBackground
from app.models.user import User
from app.schemas.ai import (
    BackgroundCreate,
    BackgroundResponse,
    SceneAssistantRequest,
    SceneProposalResponse,
)
from app.services.ai import AIProviderError, AIUnavailable, propose_scene
from app.storage import get_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ai"])


@router.post("/scene-assistant", response_model=SceneProposalResponse)
async def scene_assistant(
    payload: SceneAssistantRequest,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> dict:
    prompt = payload.prompt.strip()
    if not prompt:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Prompt is empty."
        )
    if payload.model_id is not None:
        await get_owned_model(db, payload.model_id, user)
    messages = [m.model_dump() for m in payload.messages]
    try:
        proposal = await asyncio.to_thread(propose_scene, prompt, payload.current_config, messages)
    except AIUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except AIProviderError as exc:
        code = 503 if exc.kind in ("rate_limit", "timeout") else 502
        suffix = " Please try again." if exc.retryable else ""
        raise HTTPException(status_code=code, detail=f"{exc}{suffix}") from exc
    result = {
        "summary": proposal["summary"],
        "config": proposal["config"],
        "changes": [
            {"path": c["path"], "from": c["from"], "to": c["to"]} for c in proposal["changes"]
        ],
        "warnings": proposal["warnings"],
    }
    if payload.model_id is not None:
        try:
            from app.models.ai_background import AISceneProposal

            db.add(
                AISceneProposal(
                    user_id=user.id,
                    model_id=payload.model_id,
                    prompt=prompt,
                    summary=proposal["summary"] or "",
                    config=proposal["config"].model_dump(mode="json"),
                    changes=result["changes"],
                )
            )
            await db.commit()
        except Exception:  # noqa: BLE001 — history is best-effort, proposal still valid
            logger.exception("Failed to persist AI proposal history")
            await db.rollback()
    return result


async def _enqueue_background(background_id: UUID) -> None:
    if get_settings().celery_task_always_eager:
        from app.tasks import generate_ai_background

        await asyncio.to_thread(
            lambda: generate_ai_background.apply(args=[str(background_id)]).get()
        )
        return
    from app.tasks import generate_ai_background

    generate_ai_background.delay(str(background_id))


async def get_owned_background(db: AsyncSession, background_id: UUID, user: User) -> AIBackground:
    bg = await db.get(AIBackground, background_id)
    if bg is None or bg.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Background not found")
    return bg


@router.post("/backgrounds", response_model=BackgroundResponse, status_code=status.HTTP_201_CREATED)
async def create_background(
    payload: BackgroundCreate,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> AIBackground:
    if payload.model_id is not None:
        await get_owned_model(db, payload.model_id, user)
    bg = AIBackground(
        user_id=user.id,
        model_id=payload.model_id,
        prompt=payload.prompt.strip(),
        provider=get_settings().ai_provider.lower(),
        status="queued",
    )
    db.add(bg)
    await db.commit()
    await db.refresh(bg)
    await _enqueue_background(bg.id)
    await db.refresh(bg)
    return bg


@router.get("/backgrounds/{background_id}", response_model=BackgroundResponse)
async def get_background(
    background_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> AIBackground:
    return await get_owned_background(db, background_id, user)


@router.get("/backgrounds/{background_id}/content")
async def get_background_content(
    background_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> Response:
    bg = await get_owned_background(db, background_id, user)
    if bg.status != "completed" or not bg.storage_key:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Background is not ready (status={bg.status}).",
        )
    try:
        data = get_storage().read_bytes(bg.storage_key)
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Background file is missing."
        ) from None
    return Response(content=data, media_type="image/png")


@router.post("/backgrounds/{background_id}/cancel", response_model=BackgroundResponse)
async def cancel_background(
    background_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> AIBackground:
    bg = await get_owned_background(db, background_id, user)
    if bg.status not in ("completed", "failed"):
        bg.cancel_requested = True
        if bg.status == "queued":
            bg.status = "failed"
            bg.error_message = "Cancelled by user."
        await db.commit()
        await db.refresh(bg)
    return bg
