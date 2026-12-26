"""API v1 router assembly. Add feature routers here in later stages."""

from fastapi import APIRouter

from app.api.v1 import (
    ai,
    auth,
    backgrounds,
    health,
    models,
    presets,
    projects,
    render_batches,
    render_jobs,
)

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health")
api_router.include_router(projects.router, prefix="/projects")
api_router.include_router(models.router, prefix="/models")
api_router.include_router(render_jobs.router, prefix="/render-jobs")
api_router.include_router(render_batches.router, prefix="/render-batches")
api_router.include_router(presets.router, prefix="/presets")
api_router.include_router(ai.router, prefix="/ai")
api_router.include_router(auth.router, prefix="/auth")
api_router.include_router(backgrounds.router, prefix="/backgrounds")
