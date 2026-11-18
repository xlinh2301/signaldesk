"""Comprehensive parity and contract tests for S3 Vercel Light Crawler.

Covers:
- 4-Platform extraction parity (TikTok, Facebook, Instagram, Threads)
- Per-user proxy & fallback API key injection
- Multi-tenant isolation (User A settings do not leak to User B)
- 55s timeout handling and safe error normalization (no raw HTML or secrets leaked)
- XLSX URL extraction (< 4MB limit, 413 rejection, URL column auto-detection, deduplication, 20 max)
- XLSX export generation and binary spreadsheet integrity
- Authentication enforcement on all crawler routes (401 without cookie)
- Unsupported URL domain validation (400)
"""

from __future__ import annotations

import io
import os
import time
from types import SimpleNamespace
from typing import Any

import openpyxl
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

# Ensure test secrets are configured before importing app components
os.environ["JWT_SECRET"] = "test-jwt-super-secret-key-32-bytes!!"
os.environ["SETTINGS_ENCRYPTION_KEY"] = "test-encryption-key-for-settings-32!"

from api.index import app
from api.light.auth import SESSION_COOKIE_NAME, create_session_token
from api.light.crawler.adapter import CrawlerSettings, NativeCrawlerAdapter, detect_platform, normalize_row
from api.light.crawler.spreadsheet import MAX_FILE_SIZE_BYTES, export_rows_to_xlsx, extract_urls_from_xlsx
from api.light.db import get_db
from api.light.models import Base, User, UserSettings


@pytest.fixture(autouse=True)
def test_db():
    """Create isolated in-memory SQLite database per test run."""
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


@pytest.fixture
def client():
    return TestClient(app)


def _create_authenticated_client(email: str = "user@example.com") -> tuple[TestClient, str]:
    c = TestClient(app)
    reg_resp = c.post(
        "/api/auth/register",
        json={"email": email, "password": "Password12345!"},
    )
    assert reg_resp.status_code == 201
    user_id = reg_resp.json()["id"]

    login_resp = c.post(
        "/api/auth/login",
        json={"email": email, "password": "Password12345!"},
    )
    assert login_resp.status_code == 200
    assert SESSION_COOKIE_NAME in login_resp.cookies
    return c, user_id


# -------------------------------------------------------------------------
# 1. Auth Enforcement & Domain Validation Tests
# -------------------------------------------------------------------------

def test_crawler_routes_require_authentication(client):
    r_one = client.post("/api/crawler/one", json={"url": "https://www.tiktok.com/@user/video/1"})
    assert r_one.status_code == 401

    r_extract = client.post(
        "/api/crawler/extract-urls",
        files={"file": ("test.xlsx", b"dummy", "application/octet-stream")},
    )
    assert r_extract.status_code == 401

    r_export = client.post("/api/crawler/export", json={"rows": []})
    assert r_export.status_code == 401


def test_unsupported_url_domain_returns_400():
    c, _ = _create_authenticated_client("domain_test@example.com")
    resp = c.post("/api/crawler/one", json={"url": "https://youtube.com/watch?v=dQw4w9WgXcQ"})
    assert resp.status_code == 400
    assert "Unsupported URL platform" in resp.json()["detail"]


# -------------------------------------------------------------------------
# 2. Four-Platform Extraction Parity Tests
# -------------------------------------------------------------------------

def test_tiktok_parity_and_er_calculation(monkeypatch):
    from api.light.extractors.tiktok_extractor import runner

    def fake_run(url, proxy=None):
        return SimpleNamespace(
            view=10000,
            like=500,
            comment=50,
            share=25,
            caption="TikTok video caption #fyp",
            author_username="tiktok_creator",
        )

    monkeypatch.setattr(runner, "run", fake_run)

    c, _ = _create_authenticated_client("tt_user@example.com")
    resp = c.post("/api/crawler/one", json={"url": "https://www.tiktok.com/@creator/video/123456789"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["url"] == "https://www.tiktok.com/@creator/video/123456789"
    assert data["platform"] == "tiktok"
    assert data["ok"] is True
    assert data["view"] == 10000
    assert data["like"] == 500
    assert data["comment"] == 50
    assert data["share"] == 25
    assert data["er"] == 5.75  # (500 + 50 + 25) / 10000 * 100
    assert data["caption"] == "TikTok video caption #fyp"
    assert data["author"] == "tiktok_creator"
    assert data["error"] is None


def test_facebook_parity_and_permalink_rewrite(monkeypatch):
    from api.light.extractors import facebook_extractor

    captured_url = []

    def fake_extract(url, proxy=None):
        captured_url.append(url)
        return SimpleNamespace(
            view=5000,
            like=200,
            comment=30,
            share=15,
            caption="Facebook post content",
            author_name="Facebook Page",
        )

    monkeypatch.setattr(facebook_extractor, "extract", fake_extract)

    c, _ = _create_authenticated_client("fb_user@example.com")
    permalink_url = "https://www.facebook.com/permalink.php?story_fbid=987654&id=123456"
    resp = c.post("/api/crawler/one", json={"url": permalink_url})

    assert resp.status_code == 200
    data = resp.json()
    assert data["platform"] == "facebook"
    assert data["ok"] is True
    assert data["view"] == 5000
    assert data["like"] == 200
    assert data["comment"] == 30
    assert data["share"] == 15
    assert data["er"] == 4.9  # (200 + 30 + 15) / 5000 * 100
    assert data["caption"] == "Facebook post content"
    assert data["author"] == "Facebook Page"
    assert data["error"] is None
    # Verify permalink was rewritten to canonical facebook.com/{id}/posts/{fbid}
    assert captured_url[0] == "https://www.facebook.com/123456/posts/987654"


def test_instagram_parity(monkeypatch):
    from api.light.extractors import instagram_extractor

    def fake_extract(url, proxy=None):
        return SimpleNamespace(
            view=8000,
            like=400,
            comment=40,
            caption="Instagram photo caption",
            author_name="instagram_influencer",
        )

    monkeypatch.setattr(instagram_extractor, "extract", fake_extract)

    c, _ = _create_authenticated_client("ig_user@example.com")
    resp = c.post("/api/crawler/one", json={"url": "https://www.instagram.com/p/Cxyz123abc/"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["platform"] == "instagram"
    assert data["ok"] is True
    assert data["view"] == 8000
    assert data["like"] == 400
    assert data["comment"] == 40
    assert data["share"] is None
    assert data["er"] == 5.5  # (400 + 40) / 8000 * 100
    assert data["caption"] == "Instagram photo caption"
    assert data["author"] == "instagram_influencer"
    assert data["error"] is None


def test_threads_parity_with_quote_count_aggregation(monkeypatch):
    from api.light.extractors import threads_extractor

    def fake_extract(url, proxy=None):
        return SimpleNamespace(
            like=120,
            comment=15,
            share=8,
            quote_count=4,
            caption="Threads short post",
            author_name="threads_author",
        )

    monkeypatch.setattr(threads_extractor, "extract", fake_extract)

    c, _ = _create_authenticated_client("th_user@example.com")
    resp = c.post("/api/crawler/one", json={"url": "https://www.threads.net/@threads_author/post/Cwabc123"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["platform"] == "threads"
    assert data["ok"] is True
    assert data["view"] is None
    assert data["like"] == 120
    assert data["comment"] == 15
    assert data["share"] == 12  # share(8) + quote_count(4)
    assert data["er"] is None
    assert data["caption"] == "Threads short post"
    assert data["author"] == "threads_author"
    assert data["error"] is None


# -------------------------------------------------------------------------
# 3. Per-User Proxy & Fallback Key Injection Tests
# -------------------------------------------------------------------------

def test_per_user_proxy_and_fallback_to_direct_on_failure(monkeypatch):
    from api.light.extractors.tiktok_extractor import runner

    proxy_calls = []

    def fake_run(url, proxy=None):
        proxy_calls.append(proxy)
        if proxy == "http://proxy.user.lan:8080":
            raise RuntimeError("CONNECT tunnel failed: 407 Proxy Authentication Required")
        return SimpleNamespace(
            view=10,
            like=1,
            comment=0,
            share=0,
            caption="Direct fallback",
            author_username="author",
        )

    monkeypatch.setattr(runner, "run", fake_run)

    c, _ = _create_authenticated_client("proxy_user@example.com")

    # Set user proxy setting
    put_resp = c.put(
        "/api/settings",
        json={"proxy_url": "http://proxy.user.lan:8080"},
    )
    assert put_resp.status_code == 200

    resp = c.post("/api/crawler/one", json={"url": "https://www.tiktok.com/@author/video/999"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    # First attempt used proxy, second fell back to None
    assert proxy_calls == ["http://proxy.user.lan:8080", None]


def test_fallback_provider_invoked_when_native_fails(monkeypatch):
    from api.light.extractors.tiktok_extractor import runner

    def fake_run(url, proxy=None):
        raise RuntimeError("TikTok blocked serverless IP")

    monkeypatch.setattr(runner, "run", fake_run)

    c, _ = _create_authenticated_client("fallback_user@example.com")
    c.put(
        "/api/settings",
        json={
            "crawl_api_url": "https://provider.example.com",
            "crawl_api_key": "mock-api-key-9999",  # pragma: allowlist secret
        },
    )

    recorded_requests = []

    def fake_httpx_post(url, json=None, headers=None, timeout=None):
        recorded_requests.append({"url": url, "json": json, "headers": headers})
        resp = SimpleNamespace()
        resp.status_code = 200
        resp.json = lambda: {
            "ok": True,
            "platform": "tiktok",
            "view": 5555,
            "like": 55,
            "comment": 5,
            "share": 1,
            "er": 1.1,
            "caption": "Fallback data",
            "author": "fallback_author",
        }
        return resp

    monkeypatch.setattr("httpx.post", fake_httpx_post)

    resp = c.post("/api/crawler/one", json={"url": "https://www.tiktok.com/@author/video/111"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["view"] == 5555
    assert len(recorded_requests) == 1
    assert recorded_requests[0]["url"] == "https://provider.example.com/api/enrich/one"
    assert recorded_requests[0]["headers"]["Authorization"] == "Bearer mock-api-key-9999"


def test_multi_tenant_isolation_proxy_does_not_leak(monkeypatch):
    from api.light.extractors.tiktok_extractor import runner

    proxy_per_user = []

    def fake_run(url, proxy=None):
        proxy_per_user.append(proxy)
        return SimpleNamespace(view=1, like=0, comment=0, share=0, caption="", author_username="u")

    monkeypatch.setattr(runner, "run", fake_run)

    c1, _ = _create_authenticated_client("user1@example.com")
    c1.put("/api/settings", json={"proxy_url": "http://user1-proxy.lan:8080"})

    c2, _ = _create_authenticated_client("user2@example.com")

    # User 1 crawls with proxy
    c1.post("/api/crawler/one", json={"url": "https://www.tiktok.com/@u/video/1", "force": True})
    # User 2 crawls without proxy
    c2.post("/api/crawler/one", json={"url": "https://www.tiktok.com/@u/video/2", "force": True})

    assert proxy_per_user == ["http://user1-proxy.lan:8080", None]


# -------------------------------------------------------------------------
# 4. Timeout & Safe Error Normalization Tests
# -------------------------------------------------------------------------

def test_safe_error_normalization_without_raw_html_or_secrets():
    adapter = NativeCrawlerAdapter()
    settings = CrawlerSettings(
        proxy_url="http://mock_user:mock_password@proxy.lan:8080",  # pragma: allowlist secret
        crawl_api_key="mock_secret_key_45678",  # pragma: allowlist secret
    )

    # Test via crawl_one with raising mock
    from api.light.extractors.tiktok_extractor import runner

    def fake_failing_run(url, proxy=None):
        raise RuntimeError(
            "Upstream error: <html><title>Access Denied</title><body>Error with secret mock_secret_key_45678 and http://mock_user:mock_password@proxy.lan:8080</body></html>"
        )

    runner_orig = runner.run
    runner.run = fake_failing_run
    try:
        result = adapter.crawl_one(
            "https://www.tiktok.com/@u/video/fail",
            settings=settings,
            force=True,
        )
        assert result["ok"] is False
        assert "<html>" not in result["error"].lower()
        assert "mock_password" not in result["error"]
        assert "mock_secret_key_45678" not in result["error"]
    finally:
        runner.run = runner_orig


def test_timeout_enforcement_returns_safe_ok_false(monkeypatch):
    from api.light.extractors.tiktok_extractor import runner

    def fake_slow_run(url, proxy=None):
        time.sleep(0.5)
        return SimpleNamespace(view=1, like=1, comment=0, share=0, caption="", author_username="u")

    monkeypatch.setattr(runner, "run", fake_slow_run)

    adapter = NativeCrawlerAdapter()
    # Test with very short timeout
    result = adapter.crawl_one(
        "https://www.tiktok.com/@u/video/slow",
        force=True,
        timeout=0.1,
    )
    assert result["ok"] is False
    assert "timed out" in result["error"].lower()


# -------------------------------------------------------------------------
# 5. Spreadsheet XLSX Parsing & Export Validation Tests
# -------------------------------------------------------------------------

def _generate_sample_xlsx_bytes(
    headers: list[str],
    rows: list[list[Any]],
) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_extract_urls_from_xlsx_auto_detection_and_deduplication():
    headers = ["KOL Name", "Target Video URL", "Followers"]
    rows = [
        ["Alice", "https://www.tiktok.com/@alice/video/101", 50000],
        ["Bob", "https://www.facebook.com/bob/posts/202", 12000],
        ["Alice Duplicate", "https://www.tiktok.com/@alice/video/101", 50000],  # duplicate
        ["Charlie", "https://www.instagram.com/p/303abc/", 8000],
        ["David", "https://www.threads.net/@david/post/404xyz", 2500],
        ["Invalid", "not-a-url", 100],
    ]
    xlsx_bytes = _generate_sample_xlsx_bytes(headers, rows)
    urls = extract_urls_from_xlsx(xlsx_bytes)

    assert len(urls) == 4
    assert urls == [
        "https://www.tiktok.com/@alice/video/101",
        "https://www.facebook.com/bob/posts/202",
        "https://www.instagram.com/p/303abc/",
        "https://www.threads.net/@david/post/404xyz",
    ]


def test_extract_urls_capped_at_20():
    headers = ["ID", "Link"]
    rows = [[i, f"https://www.tiktok.com/@user/video/{i}"] for i in range(30)]
    xlsx_bytes = _generate_sample_xlsx_bytes(headers, rows)
    urls = extract_urls_from_xlsx(xlsx_bytes)

    assert len(urls) == 20
    assert urls[0] == "https://www.tiktok.com/@user/video/0"
    assert urls[-1] == "https://www.tiktok.com/@user/video/19"


def test_extract_urls_oversized_file_rejected_413():
    c, _ = _create_authenticated_client("xlsx_user@example.com")
    oversized_bytes = b"0" * (MAX_FILE_SIZE_BYTES + 1024)

    resp = c.post(
        "/api/crawler/extract-urls",
        files={"file": ("large.xlsx", oversized_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp.status_code == 413
    assert "exceeds maximum allowed limit" in resp.json()["detail"].lower()


def test_extract_urls_corrupted_file_returns_400():
    c, _ = _create_authenticated_client("corrupt_user@example.com")
    resp = c.post(
        "/api/crawler/extract-urls",
        files={"file": ("corrupt.xlsx", b"not-a-real-zip-or-xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp.status_code == 400
    assert "Invalid spreadsheet" in resp.json()["detail"]


def test_export_rows_to_xlsx_integrity():
    c, _ = _create_authenticated_client("export_user@example.com")
    test_rows = [
        {
            "url": "https://www.tiktok.com/@alice/video/1",
            "platform": "tiktok",
            "ok": True,
            "view": 12000,
            "like": 1500,
            "comment": 80,
            "share": 45,
            "er": 13.54,
            "author": "alice_tt",
            "caption": "Alice dance",
            "error": None,
        },
        {
            "url": "https://www.facebook.com/broken/posts/2",
            "platform": "facebook",
            "ok": False,
            "view": None,
            "like": None,
            "comment": None,
            "share": None,
            "er": None,
            "author": None,
            "caption": None,
            "error": "Post removed or private",
        },
    ]

    resp = c.post("/api/crawler/export", json={"rows": test_rows})
    assert resp.status_code == 200
    assert "spreadsheetml" in resp.headers.get("content-type", "")
    assert "crawler_export.xlsx" in resp.headers.get("content-disposition", "")

    # Validate output with openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(resp.content))
    ws = wb.active
    data = list(ws.iter_rows(values_only=True))

    header = data[0]
    assert "URL" in header
    assert "Platform" in header
    assert "Status" in header
    assert "Views" in header

    row1 = data[1]
    assert row1[0] == "https://www.tiktok.com/@alice/video/1"
    assert row1[1] == "tiktok"
    assert row1[2] == "OK"
    assert row1[3] == 12000

    row2 = data[2]
    assert row2[0] == "https://www.facebook.com/broken/posts/2"
    assert row2[1] == "facebook"
    assert row2[2] == "Error"
    assert row2[10] == "Post removed or private"

