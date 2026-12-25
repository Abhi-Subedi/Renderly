"""API v1 router assembly. Add feature routers here in later stages."""

from fastapi import APIRouter

from app.api.v1 import health

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health")
