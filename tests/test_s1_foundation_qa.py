"""Independent QA verification test suite for Vercel Light Foundation Slice (S1)."""

from __future__ import annotations

import asyncio
from pathlib import Path
import pytest
from sqlalchemy.pool import NullPool

from api.index import app, health
from api.light.db import create_engine_for_url, normalize_database_url


def test_health_function_returns_ok() -> None:
    assert health() == {"status": "ok"}


def test_health_endpoint_asgi_dispatch() -> None:
    status_code: int | None = None
    response_body = bytearray()

    async def run_request() -> None:
        nonlocal status_code, response_body
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/health",
            "raw_path": b"/api/health",
            "query_string": b"",
            "headers": [],
        }

        async def receive() -> dict[str, object]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: dict[str, object]) -> None:
            nonlocal status_code, response_body
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            elif message["type"] == "http.response.body":
                response_body.extend(message.get("body", b""))

        await app(scope, receive, send)

    asyncio.run(run_request())
    assert status_code == 200
    assert response_body == b'{"status":"ok"}'


def test_app_routes_contain_health_and_approved_endpoints() -> None:
    routes = [route.path for route in app.routes]
    assert "/api/health" in routes
    custom_routes = set(
        r for r in routes
        if not r.startswith("/openapi") and not r.startswith("/docs") and not r.startswith("/redoc")
    )
    expected = {
        "/api/health",
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/me",
        "/api/settings",
        "/api/crawler/one",
        "/api/crawler/extract-urls",
        "/api/crawler/export",
    }
    assert custom_routes == expected



def test_database_url_normalization_success() -> None:
    assert normalize_database_url("postgresql://user:pass@host:5432/db") == "postgresql+psycopg://user:pass@host:5432/db"
    assert normalize_database_url("postgresql+psycopg://user:pass@host:5432/db") == "postgresql+psycopg://user:pass@host:5432/db"


def test_database_url_normalization_rejects_non_postgres() -> None:
    for invalid_url in [
        "mysql://user:pass@localhost/db",
        "sqlite:///test.db",
        "mongodb://localhost:27017",
        "http://localhost:5432",
        "",
    ]:
        with pytest.raises(ValueError, match="DATABASE_URL must use a PostgreSQL URL"):
            normalize_database_url(invalid_url)


def test_database_engine_uses_nullpool_without_connecting() -> None:
    engine = create_engine_for_url("postgresql://user:password@db.example/app")
    assert isinstance(engine.pool, NullPool)
    assert engine.url.drivername == "postgresql+psycopg"


def test_env_example_has_no_secrets() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env.example"
    assert env_path.exists()
    lines = env_path.read_text().splitlines()
    keys = []
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        key, sep, val = line.partition("=")
        assert sep == "=", f"Line {line} missing equals sign"
        assert val == "", f"Key {key} contains value in .env.example"
        keys.append(key)
    assert set(keys) == {"DATABASE_URL", "JWT_SECRET", "SETTINGS_ENCRYPTION_KEY"}


def test_requirements_bounded_and_pinned() -> None:
    req_path = Path(__file__).resolve().parent.parent / "requirements.txt"
    assert req_path.exists()
    lines = [line.strip() for line in req_path.read_text().splitlines() if line.strip() and not line.startswith("#")]
    packages = {line.split("==")[0]: line.split("==")[1] if "==" in line else None for line in lines}
    assert "yt-dlp" in packages
    assert packages["yt-dlp"] == "2024.12.13"
    forbidden = ["torch", "whisper", "opencv-python", "imageio-ffmpeg", "apscheduler", "reportlab", "python-docx", "pypdf"]
    for pkg in forbidden:
        assert pkg not in packages


def test_vercel_json_configuration() -> None:
    import json
    vj_path = Path(__file__).resolve().parent.parent / "vercel.json"
    assert vj_path.exists()
    vj_data = json.loads(vj_path.read_text())

    # Assert rewrites forward /api/(.*) to /api/index.py
    rewrites = vj_data.get("rewrites", [])
    assert any(r.get("source") == "/api/(.*)" and r.get("destination") == "/api/index.py" for r in rewrites)

    # Assert functions config
    fn_config = vj_data.get("functions", {}).get("api/index.py", {})
    assert fn_config.get("maxDuration") == 60
    include_files = fn_config.get("includeFiles")
    assert isinstance(include_files, str), "includeFiles must be a glob string, not an array"
    assert include_files == "api/**" or "extractors/**" in include_files


