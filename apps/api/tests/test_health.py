"""Health endpoint tests (Stage 1 exit criteria)."""


async def test_aggregate_health_returns_app_and_checks(client):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "Renderly API"
    assert body["checks"] == {"database": "ok", "redis": "ok"}
    # No secrets/connection details may leak through the health payload.
    assert "postgresql" not in str(body).lower()
    assert "redis://" not in str(body).lower()


async def test_live_returns_ok(client):
    response = await client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_returns_ready_when_dependencies_ok(client):
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"] == {"database": "ok", "redis": "ok"}


async def test_ready_returns_503_when_a_dependency_is_down(client, monkeypatch):
    import app.api.v1.health as health

    async def db_down() -> bool:
        return False

    monkeypatch.setattr(health, "check_database", db_down)

    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["checks"]["database"] == "failed"
    assert body["checks"]["redis"] == "ok"
