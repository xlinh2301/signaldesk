"""Crawler API routes for single-URL crawl, spreadsheet URL extraction, and XLSX export."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field

from api.light.crawler.adapter import CrawlerSettings, NativeCrawlerAdapter, detect_platform
from api.light.crawler.spreadsheet import MAX_FILE_SIZE_BYTES, export_rows_to_xlsx, extract_urls_from_xlsx, inspect_xlsx

router = APIRouter()
crawler_adapter = NativeCrawlerAdapter()


class CrawlOneRequest(BaseModel):
    """Payload for crawling a single social post URL."""

    url: str = Field(..., min_length=1, max_length=2048, description="Social post URL")
    force: bool = Field(default=False, description="Bypass cache and force re-crawl")


class CrawlResultResponse(BaseModel):
    """Normalized response contract for social crawl results."""

    url: str
    platform: str
    ok: bool
    view: Optional[int] = None
    like: Optional[int] = None
    comment: Optional[int] = None
    share: Optional[int] = None
    er: Optional[float] = None
    caption: Optional[str] = None
    author: Optional[str] = None
    error: Optional[str] = None


class ExtractUrlsResponse(BaseModel):
    """Response containing extracted social URLs from spreadsheet."""

    urls: list[str]
    count: int
    sheet_names: list[str] | None = None
    selected_sheet: str | None = None
    columns: list[str] | None = None


class ExportRequest(BaseModel):
    """Payload containing crawl result rows to be exported into XLSX."""

    rows: list[dict[str, Any]]


@router.post("/one", status_code=status.HTTP_200_OK, response_model=CrawlResultResponse)
def crawl_one(
    payload: CrawlOneRequest,
) -> dict[str, Any]:
    """Crawl a single public social post URL without persisted user state."""
    url = payload.url.strip()
    try:
        detect_platform(url)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported URL platform: {exc}. Supported: TikTok, Facebook, Instagram, Threads",
        ) from exc

    return crawler_adapter.crawl_one(url, settings=CrawlerSettings(), force=payload.force)


@router.post("/extract-urls", status_code=status.HTTP_200_OK, response_model=ExtractUrlsResponse)
async def extract_urls(
    file: UploadFile = File(...),
    sheet: str | None = Form(default=None),
    url_column: str | None = Form(default=None),
    include_metadata: bool = Form(default=False),
) -> dict[str, Any]:
    """Parse uploaded XLSX file (<= 4MB), detect URL column, and return unique URLs."""
    content = await file.read()
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413),
            detail="File size exceeds maximum allowed limit of 4MB",
        )

    try:
        metadata = inspect_xlsx(content, sheet) if include_metadata else None
        urls = extract_urls_from_xlsx(content, sheet, url_column)
    except ValueError as exc:
        if "exceeds maximum allowed limit" in str(exc):
            raise HTTPException(
                status_code=getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413),
                detail=str(exc),
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    response: dict[str, Any] = {"urls": urls, "count": len(urls)}
    if metadata:
        response.update(metadata)
    return response


@router.post("/export", status_code=status.HTTP_200_OK)
def export_results(
    payload: ExportRequest,
) -> Response:
    """Export crawl rows into downloadable XLSX spreadsheet."""
    xlsx_bytes = export_rows_to_xlsx(payload.rows)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=crawler_export.xlsx"},
    )
