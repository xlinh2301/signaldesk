"""Spreadsheet utilities for URL batch extraction and crawl result export."""

from __future__ import annotations

import io
import re
from typing import Any, Optional
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

MAX_FILE_SIZE_BYTES = 4 * 1024 * 1024  # 4MB limit
MAX_BATCH_URLS = 20

_URL_RE = re.compile(
    r"(tiktok\.com|facebook\.com|fb\.watch|instagram\.com|threads\.net|threads\.com)", re.I
)

EXPORT_HEADERS = [
    "URL",
    "Platform",
    "Status",
    "Views",
    "Likes",
    "Comments",
    "Shares",
    "ER (%)",
    "Author",
    "Caption",
    "Error",
]


def is_social_url(value: Any) -> bool:
    """Check if value is a valid string matching supported social domains."""
    if not isinstance(value, str):
        return False
    val = value.strip()
    return bool(_URL_RE.search(val)) and (val.startswith("http://") or val.startswith("https://"))


def extract_urls_from_xlsx(
    file_bytes: bytes,
    sheet_name: str | None = None,
    url_column: str | None = None,
) -> list[str]:
    """Parse XLSX file, detect URL column, and return unique URLs up to MAX_BATCH_URLS.

    Raises:
        ValueError: If file exceeds 4MB, is corrupted/empty, or no valid sheet found.
    """
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise ValueError(f"File size exceeds maximum allowed limit of 4MB ({len(file_bytes)} bytes)")

    if not file_bytes:
        raise ValueError("Uploaded file is empty")

    try:
        wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError(f"Invalid spreadsheet file: {exc}") from exc

    sheet_names = wb.sheetnames
    if not sheet_names:
        raise ValueError("Spreadsheet has no sheets")

    if sheet_name and sheet_name not in sheet_names:
        raise ValueError(f"Unknown spreadsheet sheet: {sheet_name}")
    ws = wb[sheet_name or sheet_names[0]]
    raw_rows: list[list[Any]] = [list(r) for r in ws.iter_rows(values_only=True)]

    if not raw_rows:
        return []

    # A selected column is an explicit override; otherwise detect the column
    # containing the most supported URLs.
    num_cols = max(len(r) for r in raw_rows) if raw_rows else 0
    if num_cols == 0:
        return []

    best_col_idx = -1
    if url_column:
        headers = [str(value).strip() if value is not None else "" for value in raw_rows[0]]
        if url_column in headers:
            best_col_idx = headers.index(url_column)
        else:
            raise ValueError(f"Unknown spreadsheet URL column: {url_column}")
    best_hit_count = 0

    # Test each column for social URL count
    for col_idx in range(num_cols):
        if best_col_idx >= 0:
            break
        hits = 0
        for row in raw_rows:
            if col_idx < len(row):
                cell_val = row[col_idx]
                if is_social_url(cell_val):
                    hits += 1
        if hits > best_hit_count:
            best_hit_count = hits
            best_col_idx = col_idx

    found_urls: list[str] = []
    seen: set[str] = set()

    if best_col_idx >= 0:
        # Extract from the best URL column
        for row in raw_rows:
            if best_col_idx < len(row):
                val = row[best_col_idx]
                if is_social_url(val):
                    cleaned = str(val).strip()
                    if cleaned not in seen:
                        seen.add(cleaned)
                        found_urls.append(cleaned)
                        if len(found_urls) >= MAX_BATCH_URLS:
                            break
    else:
        # Fallback: scan any cell in row order
        for row in raw_rows:
            for cell in row:
                if is_social_url(cell):
                    cleaned = str(cell).strip()
                    if cleaned not in seen:
                        seen.add(cleaned)
                        found_urls.append(cleaned)
                        if len(found_urls) >= MAX_BATCH_URLS:
                            break
            if len(found_urls) >= MAX_BATCH_URLS:
                break

    return found_urls


def inspect_xlsx(file_bytes: bytes, sheet_name: str | None = None) -> dict[str, Any]:
    """Return ephemeral workbook choices for the public UI."""
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise ValueError(f"File size exceeds maximum allowed limit of 4MB ({len(file_bytes)} bytes)")
    if not file_bytes:
        raise ValueError("Uploaded file is empty")
    try:
        wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError(f"Invalid spreadsheet file: {exc}") from exc
    names = wb.sheetnames
    if not names:
        raise ValueError("Spreadsheet has no sheets")
    selected = sheet_name or names[0]
    if selected not in names:
        raise ValueError(f"Unknown spreadsheet sheet: {selected}")
    rows = [list(row) for row in wb[selected].iter_rows(values_only=True)]
    columns = [str(value).strip() for value in (rows[0] if rows else []) if value is not None and str(value).strip()]
    return {"sheet_names": names, "selected_sheet": selected, "columns": columns}


def export_rows_to_xlsx(rows: list[dict[str, Any]]) -> bytes:
    """Generate XLSX binary content for a list of normalized crawl result rows."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Crawl Results"

    ws.append(EXPORT_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for row in rows:
        status_str = "OK" if row.get("ok") else "Error"
        ws.append([
            row.get("url") or "",
            row.get("platform") or "",
            status_str,
            row.get("view") if row.get("view") is not None else "",
            row.get("like") if row.get("like") is not None else "",
            row.get("comment") if row.get("comment") is not None else "",
            row.get("share") if row.get("share") is not None else "",
            row.get("er") if row.get("er") is not None else "",
            row.get("author") or "",
            row.get("caption") or "",
            row.get("error") or "",
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
