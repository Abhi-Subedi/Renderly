"""Celery smoke test: the ping task runs eagerly in-process (no broker needed)."""

from app import tasks


def test_ping_task_returns_pong():
    assert tasks.ping.apply().get() == "pong"
