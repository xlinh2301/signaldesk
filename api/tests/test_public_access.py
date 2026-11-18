from __future__ import annotations

import io
import asyncio
import sys

import openpyxl

from api.index import app


def test_public_app_exposes_health_and_crawler_but_not_account_routes() -> None:
    paths = set(app.openapi()["paths"])

    assert "/api/health" in paths
    assert "/api/crawler/one" in paths
    assert "/api/crawler/extract-urls" in paths
    assert "/api/crawler/export" in paths
    assert not any(path.startswith("/api/auth") for path in paths)
    assert not any(path.startswith("/api/settings") for path in paths)


def test_public_app_import_does_not_load_database_or_auth_dependencies() -> None:
    assert "api.light.db" not in sys.modules
    assert "api.light.auth" not in sys.modules


def test_anonymous_crawl_does_not_require_auth_or_database(monkeypatch) -> None:
    from api.light.routes import crawler

    monkeypatch.setattr(
        crawler.crawler_adapter,
        "crawl_one",
        lambda url, settings, force: {
            "url": url,
            "platform": "tiktok",
            "ok": True,
            "view": 10,
            "like": 1,
            "comment": 2,
            "share": 0,
            "er": 30.0,
            "caption": "public",
            "author": "demo",
            "error": None,
        },
    )

    from api.light.routes.crawler import CrawlOneRequest, crawl_one

    response = crawl_one(CrawlOneRequest(url="https://www.tiktok.com/@demo/video/123"))

    assert response["ok"] is True


def test_anonymous_spreadsheet_extract_and_export_are_public() -> None:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["URL"])
    sheet.append(["https://www.instagram.com/p/demo/"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    from api.light.routes.crawler import ExportRequest, export_results, extract_urls

    class MemoryUpload:
        async def read(self) -> bytes:
            return buffer.getvalue()

    upload = MemoryUpload()
    extracted = asyncio.run(extract_urls(upload, None, None, False))
    exported = export_results(ExportRequest(rows=[{"url": "https://www.instagram.com/p/demo/", "platform": "instagram", "ok": True}]))

    assert extracted == {"urls": ["https://www.instagram.com/p/demo/"], "count": 1}
    assert exported.media_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
