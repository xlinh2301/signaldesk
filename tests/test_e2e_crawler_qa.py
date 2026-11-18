"""Comprehensive End-to-End (E2E) Quality Assurance integration and contract test suite.

Tests full flows across S1-S4:
1. Complete user lifecycle: Registration -> Auth Profile -> Encrypted Settings Configuration ->
   Masked Reads -> Single URL Mock Crawl -> XLSX Export & Binary Parsing.
2. Multi-tenant isolation: Cross-tenant isolation of settings, proxies, and Apify secrets.
3. Cryptographic security at rest: Direct database inspection ensuring no plaintext tokens.
4. Spreadsheet boundary & safety limits: 4MB max payload, 20 URLs batch capping, corrupt file rejection.
5. Strict unauthenticated route enforcement.
"""

from __future__ import annotations

import io
import os
from types import SimpleNamespace
import openpyxl
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

# Ensure test secrets are configured
os.environ["JWT_SECRET"] = "test-jwt-super-secret-key-32-bytes!!"
os.environ["SETTINGS_ENCRYPTION_KEY"] = "test-encryption-key-for-settings-32!"

from api.index import app
from api.light.auth import SESSION_COOKIE_NAME
from api.light.crypto import decrypt_secret
from api.light.db import get_db
from api.light.models import Base, User, UserSettings


@pytest.fixture(autouse=True)
def test_db():
    """Create fresh isolated in-memory SQLite database per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        session = testing_session_local()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield testing_session_local
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def _register_and_login(client: TestClient, email: str, password: str = "P@ssword12345!") -> dict:
    reg_resp = client.post("/api/auth/register", json={"email": email, "password": password})
    assert reg_resp.status_code == 201
    user_data = reg_resp.json()

    login_resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200
    assert SESSION_COOKIE_NAME in login_resp.cookies
    return user_data


def test_full_e2e_crawler_workflow(test_db, monkeypatch):
    """Verify complete end-to-end user journey from registration to crawl and export."""
    client = TestClient(app)

    # 1. Register & Authenticate User
    user = _register_and_login(client, "e2e_user@example.com")
    assert user["email"] == "e2e_user@example.com"

    # 2. Verify /api/auth/me returns the authenticated identity
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "e2e_user@example.com"

    # 3. Configure per-user settings with proxy and Apify/Crawl API token via PUT
    raw_key = "crawl_api_secret_token_123456789"
    raw_proxy = "http://user:proxypass@gate.proxy.example:8080"
    settings_payload = {
        "proxy_url": raw_proxy,
        "crawl_api_key": raw_key,
        "crawl_api_url": "https://api.crawlprovider.com",
    }
    update_resp = client.put("/api/settings", json=settings_payload)
    assert update_resp.status_code == 200
    updated_body = update_resp.json()
    assert updated_body["crawl_api_url"] == "https://api.crawlprovider.com"
    # Secrets must be masked in response
    assert updated_body["crawl_api_key"]["is_set"] is True
    assert updated_body["crawl_api_key"]["masked_value"].startswith("****")
    assert raw_key not in str(updated_body)
    assert updated_body["proxy_url"]["is_set"] is True
    assert "proxypass" not in str(updated_body)

    # 4. Verify settings read endpoint returns masked secret
    read_resp = client.get("/api/settings")
    assert read_resp.status_code == 200
    read_body = read_resp.json()
    assert read_body["crawl_api_url"] == "https://api.crawlprovider.com"
    assert read_body["crawl_api_key"]["is_set"] is True
    assert raw_key not in str(read_body)

    # 5. Database Inspection: Verify encryption at rest
    session = test_db()
    try:
        db_settings = session.query(UserSettings).filter(UserSettings.user_id == user["id"]).first()
        assert db_settings is not None
        assert db_settings.crawl_api_key_encrypted is not None
        # Plaintext token must NEVER be stored unencrypted in the DB
        assert raw_key not in db_settings.crawl_api_key_encrypted
        assert "proxypass" not in db_settings.proxy_url_encrypted
        # Can decrypt correctly with master key
        assert decrypt_secret(db_settings.crawl_api_key_encrypted) == raw_key
        assert decrypt_secret(db_settings.proxy_url_encrypted) == raw_proxy
    finally:
        session.close()

    # 6. Mock Crawler Extractor and perform single crawl
    from api.light.extractors.tiktok_extractor import runner

    mock_crawl_result = SimpleNamespace(
        view=50000,
        like=4000,
        comment=200,
        share=300,
        caption="E2E Test Video Caption #viral",
        author_username="e2e_creator",
    )

    def fake_tiktok_run(url, proxy=None):
        assert proxy == raw_proxy
        return mock_crawl_result

    monkeypatch.setattr(runner, "run", fake_tiktok_run)

    target_url = "https://www.tiktok.com/@creator/video/718293847561029384"
    crawl_resp = client.post("/api/crawler/one", json={"url": target_url})
    assert crawl_resp.status_code == 200
    crawl_data = crawl_resp.json()
    assert crawl_data["ok"] is True
    assert crawl_data["platform"] == "tiktok"
    assert crawl_data["url"] == target_url
    assert crawl_data["view"] == 50000
    assert crawl_data["like"] == 4000
    assert crawl_data["comment"] == 200
    assert crawl_data["share"] == 300
    # Engagement rate: (4000 + 200 + 300) / 50000 * 100 = 9.0%
    assert crawl_data["er"] == 9.0
    assert crawl_data["caption"] == "E2E Test Video Caption #viral"
    assert crawl_data["author"] == "e2e_creator"
    assert crawl_data["error"] is None

    # 7. Export result to XLSX and verify binary spreadsheet integrity
    export_payload = {"rows": [crawl_data]}
    export_resp = client.post("/api/crawler/export", json=export_payload)
    assert export_resp.status_code == 200
    assert "spreadsheetml.sheet" in export_resp.headers["content-type"]
    assert "attachment; filename=crawler_export.xlsx" in export_resp.headers["content-disposition"]

    # Read binary bytes into openpyxl and verify cells
    wb = openpyxl.load_workbook(io.BytesIO(export_resp.content))
    sheet = wb.active
    assert sheet is not None
    headers = [cell.value for cell in sheet[1]]
    assert "Platform" in headers
    assert "URL" in headers
    assert "Caption" in headers
    assert "ER (%)" in headers

    row2_vals = [cell.value for cell in sheet[2]]
    assert "tiktok" in row2_vals
    assert target_url in row2_vals
    assert "E2E Test Video Caption #viral" in row2_vals
    assert 9.0 in row2_vals


def test_multi_tenant_isolation_boundary(test_db):
    """Verify strict tenant isolation between User A and User B."""
    client_a = TestClient(app)
    client_b = TestClient(app)

    user_a = _register_and_login(client_a, "alice@tenant.com")
    user_b = _register_and_login(client_b, "bob@tenant.com")

    # User A sets proxy and secret
    client_a.put("/api/settings", json={"proxy_url": "http://proxy_a:8080", "crawl_api_key": "apify_key_alice_A1B2C3D4"})
    # User B sets different proxy and secret
    client_b.put("/api/settings", json={"proxy_url": "http://proxy_b:9090", "crawl_api_key": "apify_key_bob_Z9Y8X7W6"})

    # Check User A reads
    resp_a = client_a.get("/api/settings")
    assert resp_a.status_code == 200
    body_a = resp_a.json()
    assert body_a["proxy_url"]["masked_value"].endswith("8080")
    assert body_a["crawl_api_key"]["masked_value"].endswith("C3D4")
    assert "Z9Y8X7W6" not in str(body_a)
    assert "9090" not in str(body_a)

    # Check User B reads
    resp_b = client_b.get("/api/settings")
    assert resp_b.status_code == 200
    body_b = resp_b.json()
    assert body_b["proxy_url"]["masked_value"].endswith("9090")
    assert body_b["crawl_api_key"]["masked_value"].endswith("X7W6")
    assert "A1B2C3D4" not in str(body_b)
    assert "8080" not in str(body_b)

    # Ensure cross-tenant token or cookie tampering cannot access each other
    session = test_db()
    try:
        settings_a = session.query(UserSettings).filter(UserSettings.user_id == user_a["id"]).first()
        settings_b = session.query(UserSettings).filter(UserSettings.user_id == user_b["id"]).first()
        # Ciphertexts must be distinct
        assert settings_a.crawl_api_key_encrypted != settings_b.crawl_api_key_encrypted
        assert settings_a.proxy_url_encrypted != settings_b.proxy_url_encrypted
    finally:
        session.close()


def test_spreadsheet_batch_and_safety_limits(test_db):
    """Verify spreadsheet upload limits: 4MB max, 20 URLs cap, corrupt file handling."""
    client = TestClient(app)
    _register_and_login(client, "limits_tester@example.com")

    # 1. 25 URLs in workbook -> must be capped at 20
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Target Links"])
    for i in range(25):
        ws.append([f"https://www.tiktok.com/@user/video/{100000000000000000 + i}"])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    resp_cap = client.post(
        "/api/crawler/extract-urls",
        files={"file": ("batch25.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp_cap.status_code == 200
    urls = resp_cap.json()["urls"]
    assert len(urls) == 20

    # 2. Oversized file (> 4MB) -> HTTP 413 Payload Too Large
    huge_bytes = b"0" * (4 * 1024 * 1024 + 1024)
    resp_huge = client.post(
        "/api/crawler/extract-urls",
        files={"file": ("huge.xlsx", huge_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp_huge.status_code == 413
    assert "4MB" in resp_huge.json()["detail"]

    # 3. Corrupt file -> HTTP 400 Bad Request
    corrupt_bytes = b"not a valid zip or xlsx file content"
    resp_corrupt = client.post(
        "/api/crawler/extract-urls",
        files={"file": ("corrupt.xlsx", corrupt_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp_corrupt.status_code == 400
    assert "Invalid spreadsheet file" in resp_corrupt.json()["detail"]


def test_unauthenticated_barrier():
    """Verify all protected API routes reject unauthenticated requests with HTTP 401."""
    client = TestClient(app)

    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/settings").status_code == 401
    assert client.put("/api/settings", json={}).status_code == 401
    assert client.post("/api/crawler/one", json={"url": "https://www.tiktok.com/@user/video/1"}).status_code == 401
    assert client.post("/api/crawler/extract-urls", files={"file": ("t.xlsx", b"", "text/plain")}).status_code == 401
    assert client.post("/api/crawler/export", json={"rows": []}).status_code == 401
