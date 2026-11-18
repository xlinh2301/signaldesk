"""Regression coverage for Vercel database configuration boundaries."""

import pytest
from fastapi import HTTPException

from api.light.db import get_database_url, get_db


def test_register_database_dependency_returns_502_when_vercel_url_is_missing(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("VERCEL", "1")

    with pytest.raises(HTTPException) as exc_info:
        next(get_db())

    assert exc_info.value.status_code == 502
    assert exc_info.value.detail == "Database is not configured for Vercel"


def test_vercel_rejects_sqlite_database_url_before_register_query(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("VERCEL", "1")

    with pytest.raises(HTTPException) as exc_info:
        next(get_db())

    assert exc_info.value.status_code == 502
    assert exc_info.value.detail == "Vercel requires PostgreSQL DATABASE_URL"


def test_local_environment_keeps_sqlite_fallback(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)

    assert get_database_url() == "sqlite:///:memory:"
