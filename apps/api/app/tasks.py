"""Celery tasks for the regular-Python worker.

Stage 1: only `ping`, used to smoke-test API → Redis → worker plumbing.
Real preparation/rendering tasks are added in Stages 3–4 and will invoke
Blender via subprocess with JSON contracts (ADR-0002) — not by importing it.
"""

from app.worker import celery_app


@celery_app.task(name="app.tasks.ping")
def ping() -> str:
    return "pong"
