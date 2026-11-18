from __future__ import annotations

from sqlalchemy.pool import NullPool

from api.index import app, health
from api.light.db import create_engine_for_url, normalize_database_url


def test_health_returns_a_non_sensitive_readiness_payload() -> None:
    assert health() == {"status": "ok"}
    assert any(route.path == "/api/health" for route in app.routes)


def test_fallback_health_routes() -> None:
    from starlette.testclient import TestClient

    client = TestClient(app)
    for path in ("/api/health", "/health", "/", "/api", "/api/"):
        res = client.get(path)
        assert res.status_code == 200
        assert res.json() == {"status": "ok"}


def test_database_url_normalization_accepts_postgresql_and_psycopg_urls() -> None:
    assert normalize_database_url("postgresql://user:password@db.example/app") == (
        "postgresql+psycopg://user:password@db.example/app"
    )
    assert normalize_database_url("postgresql+psycopg://user:password@db.example/app") == (
        "postgresql+psycopg://user:password@db.example/app"
    )


def test_database_engine_uses_null_pool_without_connecting() -> None:
    engine = create_engine_for_url("postgresql://user:password@db.example/app")

    assert isinstance(engine.pool, NullPool)
