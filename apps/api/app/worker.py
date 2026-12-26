"""Celery application — runs in the regular Python environment.

Architecture rule (ADR-0002): Celery workers NEVER import Blender code.
When rendering arrives (Stage 4), this worker will launch Blender as an
isolated headless subprocess and exchange data via JSON files:

    blender --background --python workers/blender/render.py -- --input job.json

Stage 1 defines the app plus a `ping` smoke task. Stage 2 adds
`process_model` (metadata extraction on the preparation queue).
No rendering is implemented here.
"""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "renderly",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    # Queues created now so later stages slot in without broker changes:
    #   system      — housekeeping/smoke tasks (Stage 1)
    #   preparation — automatic scene prep (Stage 3)
    #   rendering   — Blender renders (Stage 4)
    task_routes={
        "app.tasks.ping": {"queue": "system"},
        "app.tasks.process_model": {"queue": "preparation"},
        "app.tasks.render_model": {"queue": "rendering"},
        "app.tasks.generate_ai_background": {"queue": "preparation"},
    },
)
