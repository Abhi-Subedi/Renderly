"""API v1 router assembly. Add feature routers here in later stages."""

from fastapi import APIRouter

from app.api.v1 import health, models, projects

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health")
api_router.include_router(projects.router, prefix="/projects")
api_router.include_router(models.router, prefix="/models")
