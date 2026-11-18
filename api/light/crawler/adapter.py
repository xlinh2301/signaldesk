"""Native crawler adapter with per-user settings, 55s timeout, and normalized contract."""

from __future__ import annotations

import concurrent.futures
import logging
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Optional
import urllib.parse

import httpx

logger = logging.getLogger(__name__)

_PROXY_FAILURE_MARKERS = (
    "407 proxy authentication required",
    "401 proxy authentication required",
    "connect tunnel failed",
    "proxyerror",
)

_FB_PERMALINK_RE = re.compile(r"permalink\.php\?.*story_fbid=([^&]+).*?[?&]id=(\d+)", re.I)


@dataclass
class CrawlerSettings:
    """Per-request crawler configuration from authenticated user settings."""

    proxy_url: Optional[str] = None
    crawl_api_url: Optional[str] = None
    crawl_api_key: Optional[str] = None


def _is_proxy_failure(error: BaseException) -> bool:
    message = str(error).lower()
    return any(marker in message for marker in _PROXY_FAILURE_MARKERS)


def _sanitize_error(error: Any, secrets: Optional[list[str]] = None) -> str:
    if not error:
        return "Unknown error"
    text = str(error)
    # Never leak raw HTML
    lower_text = text.lower()
    if any(tag in lower_text for tag in ("<html", "<body", "<!doctype", "<script", "<div", "</")):
        text = "Upstream server returned an HTML error response"
    # Redact URL credentials
    text = re.sub(r"://([^:@\s]+):([^@\s]+)@", "://[REDACTED]:[REDACTED]@", text)
    # Redact provided secrets
    if secrets:
        for s in secrets:
            if s and len(s) > 3 and s in text:
                text = text.replace(s, "[REDACTED]")
    if len(text) > 200:
        text = text[:197] + "..."
    return text


def _er(like: Any, comment: Any, share: Any, view: Any) -> Optional[float]:
    try:
        v = int(view)
        if v <= 0:
            return None
        total = int(like or 0) + int(comment or 0) + int(share or 0)
        return round(total / v * 100, 2)
    except (TypeError, ValueError):
        return None


def _fb_rewrite(url: str) -> str:
    """Rewrite permalink.php?story_fbid=X&id=Y to facebook.com/{Y}/posts/{X}."""
    m = _FB_PERMALINK_RE.search(url)
    if m:
        story_fbid, page_id = m.group(1), m.group(2)
        return f"https://www.facebook.com/{page_id}/posts/{story_fbid}"
    if "permalink.php" in url.lower():
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        sid = (q.get("story_fbid") or [""])[0]
        pid = (q.get("id") or [""])[0]
        if sid and pid:
            return f"https://www.facebook.com/{pid}/posts/{sid}"
    return url


def detect_platform(url: str) -> str:
    """Return platform identifier or raise ValueError for unsupported domain."""
    low = url.lower()
    if "tiktok.com" in low:
        return "tiktok"
    if "facebook.com" in low or "fb.watch" in low:
        return "facebook"
    if "instagram.com" in low:
        return "instagram"
    if "threads.net" in low or "threads.com" in low:
        return "threads"
    raise ValueError(f"Unsupported platform for URL: {url}")


def normalize_row(
    url: str,
    platform: str,
    ok: bool,
    view: Optional[int] = None,
    like: Optional[int] = None,
    comment: Optional[int] = None,
    share: Optional[int] = None,
    er: Optional[float] = None,
    caption: Optional[str] = None,
    author: Optional[str] = None,
    error: Optional[str] = None,
) -> dict[str, Any]:
    return {
        "url": url,
        "platform": platform,
        "ok": bool(ok),
        "view": view,
        "like": like,
        "comment": comment,
        "share": share,
        "er": er,
        "caption": caption,
        "author": author,
        "error": error,
    }


class NativeCrawlerAdapter:
    """Crawler adapter executing platform extractors under per-user settings."""

    def __init__(self, ttl: float = 300.0, max_cache_entries: int = 256) -> None:
        self._cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._ttl = ttl
        self._max_cache = max_cache_entries

    def _norm_url(self, url: str) -> str:
        return url.strip().split("?")[0].rstrip("/").lower()

    def _legacy_crawl(self, url: str, settings: CrawlerSettings) -> dict[str, Any]:
        if not settings.crawl_api_url:
            return normalize_row(
                url=url,
                platform=detect_platform(url),
                ok=False,
                error="No fallback crawler API configured",
            )
        endpoint = f"{settings.crawl_api_url.rstrip('/')}/api/enrich/one"
        headers: dict[str, str] = {}
        if settings.crawl_api_key:
            headers["Authorization"] = f"Bearer {settings.crawl_api_key}"
        try:
            resp = httpx.post(endpoint, json={"url": url}, headers=headers, timeout=25.0)
            if resp.status_code >= 400:
                return normalize_row(
                    url=url,
                    platform=detect_platform(url),
                    ok=False,
                    error=f"Fallback crawl provider returned HTTP {resp.status_code}",
                )
            payload = resp.json()
            if not isinstance(payload, dict):
                return normalize_row(
                    url=url,
                    platform=detect_platform(url),
                    ok=False,
                    error="Fallback crawl provider returned non-object response",
                )
            platform = payload.get("platform") or detect_platform(url)
            return normalize_row(
                url=url,
                platform=platform,
                ok=bool(payload.get("ok")),
                view=payload.get("view"),
                like=payload.get("like"),
                comment=payload.get("comment"),
                share=payload.get("share"),
                er=payload.get("er"),
                caption=payload.get("caption"),
                author=payload.get("author"),
                error=_sanitize_error(payload.get("error"), [settings.crawl_api_key or ""]),
            )
        except Exception as exc:
            return normalize_row(
                url=url,
                platform=detect_platform(url),
                ok=False,
                error=_sanitize_error(f"Fallback crawl provider error: {exc}", [settings.crawl_api_key or ""]),
            )

    def _crawl_facebook(self, url: str, settings: CrawlerSettings) -> dict[str, Any]:
        from api.light.extractors.facebook_extractor import extract as fb_extract

        target = _fb_rewrite(url)
        proxy = settings.proxy_url
        m = None
        last_err: Exception | None = None
        attempts = [proxy]

        for attempt_proxy in attempts:
            for _ in range(2):
                try:
                    m = fb_extract(target, proxy=attempt_proxy)
                    break
                except Exception as e:
                    last_err = e
                    if _is_proxy_failure(e):
                        break
                    time.sleep(0.5)
            if m is not None:
                break
            if proxy and attempt_proxy == proxy and last_err and _is_proxy_failure(last_err):
                attempts.append(None)
                continue
            break

        if m is None:
            return normalize_row(
                url=url,
                platform="facebook",
                ok=False,
                error=_sanitize_error(f"Facebook: {last_err}", [proxy or ""]),
            )

        like = getattr(m, "like", None)
        comment = getattr(m, "comment", None)
        share = getattr(m, "share", None)
        view = getattr(m, "view", None)
        ok = any(v is not None for v in (like, comment, share, view))
        if not ok:
            hint = "" if proxy else " (no proxy configured in settings)"
            return normalize_row(
                url=url,
                platform="facebook",
                ok=False,
                error=f"Could not extract Facebook metrics{hint}",
            )

        return normalize_row(
            url=url,
            platform="facebook",
            ok=True,
            view=view,
            like=like,
            comment=comment,
            share=share,
            er=_er(like, comment, share, view),
            caption=getattr(m, "caption", None),
            author=getattr(m, "author_name", None),
        )

    def _crawl_instagram(self, url: str, settings: CrawlerSettings) -> dict[str, Any]:
        from api.light.extractors.instagram_extractor import extract as ig_extract

        proxy = settings.proxy_url
        m = None
        try:
            m = ig_extract(url, proxy=proxy)
        except Exception as e:
            if proxy and _is_proxy_failure(e):
                try:
                    m = ig_extract(url, proxy=None)
                except Exception as direct_err:
                    return normalize_row(
                        url=url,
                        platform="instagram",
                        ok=False,
                        error=_sanitize_error(direct_err, [proxy or ""]),
                    )
            else:
                return normalize_row(
                    url=url,
                    platform="instagram",
                    ok=False,
                    error=_sanitize_error(e, [proxy or ""]),
                )

        like, comment, view = getattr(m, "like", None), getattr(m, "comment", None), getattr(m, "view", None)
        ok = any(v is not None for v in (like, comment, view))
        if not ok:
            return normalize_row(
                url=url,
                platform="instagram",
                ok=False,
                error="Could not extract Instagram data (post may be private, removed, or proxy required)",
            )

        return normalize_row(
            url=url,
            platform="instagram",
            ok=True,
            view=view,
            like=like,
            comment=comment,
            share=None,
            er=_er(like, comment, None, view),
            caption=getattr(m, "caption", None),
            author=getattr(m, "author_name", None),
        )

    def _crawl_threads(self, url: str, settings: CrawlerSettings) -> dict[str, Any]:
        from api.light.extractors.threads_extractor import extract as th_extract

        proxy = settings.proxy_url
        m = None
        try:
            m = th_extract(url, proxy=proxy)
        except Exception as e:
            if proxy and _is_proxy_failure(e):
                try:
                    m = th_extract(url, proxy=None)
                except Exception as direct_err:
                    return normalize_row(
                        url=url,
                        platform="threads",
                        ok=False,
                        error=_sanitize_error(direct_err, [proxy or ""]),
                    )
            else:
                return normalize_row(
                    url=url,
                    platform="threads",
                    ok=False,
                    error=_sanitize_error(e, [proxy or ""]),
                )

        like, comment = getattr(m, "like", None), getattr(m, "comment", None)
        raw_share = getattr(m, "share", None)
        raw_quote = getattr(m, "quote_count", None)
        share = (raw_share or 0) + (raw_quote or 0) if (raw_share is not None or raw_quote is not None) else None
        ok = any(v is not None for v in (like, comment, share))
        if not ok:
            return normalize_row(
                url=url,
                platform="threads",
                ok=False,
                error="Could not extract Threads data (post may be private or removed)",
            )

        return normalize_row(
            url=url,
            platform="threads",
            ok=True,
            view=None,
            like=like,
            comment=comment,
            share=share,
            er=None,
            caption=getattr(m, "caption", None),
            author=getattr(m, "author_name", None),
        )

    def _crawl_tiktok(self, url: str, settings: CrawlerSettings) -> dict[str, Any]:
        from api.light.extractors.tiktok_extractor import runner

        proxy = settings.proxy_url
        m = None
        try:
            m = runner.run(url, proxy=proxy)
        except Exception as e:
            if proxy and _is_proxy_failure(e):
                try:
                    m = runner.run(url, proxy=None)
                except Exception as direct_err:
                    return normalize_row(
                        url=url,
                        platform="tiktok",
                        ok=False,
                        error=_sanitize_error(direct_err, [proxy or ""]),
                    )
            else:
                return normalize_row(
                    url=url,
                    platform="tiktok",
                    ok=False,
                    error=_sanitize_error(e, [proxy or ""]),
                )

        like = getattr(m, "like", None)
        comment = getattr(m, "comment", None)
        share = getattr(m, "share", None)
        view = getattr(m, "view", None)
        ok = any(v is not None for v in (like, comment, share, view))
        if not ok:
            return normalize_row(
                url=url,
                platform="tiktok",
                ok=False,
                error="Could not extract TikTok data (video may be private, removed, or blocked)",
            )

        return normalize_row(
            url=url,
            platform="tiktok",
            ok=True,
            view=view,
            like=like,
            comment=comment,
            share=share,
            er=_er(like, comment, share, view),
            caption=getattr(m, "caption", None),
            author=getattr(m, "author_username", None),
        )

    def _execute_native(self, url: str, platform: str, settings: CrawlerSettings) -> dict[str, Any]:
        if platform == "tiktok":
            return self._crawl_tiktok(url, settings)
        elif platform == "facebook":
            return self._crawl_facebook(url, settings)
        elif platform == "instagram":
            return self._crawl_instagram(url, settings)
        elif platform == "threads":
            return self._crawl_threads(url, settings)
        else:
            raise ValueError(f"Unsupported platform: {platform}")

    def crawl_one(
        self,
        url: str,
        settings: Optional[CrawlerSettings] = None,
        force: bool = False,
        timeout: float = 55.0,
    ) -> dict[str, Any]:
        """Crawl a single URL enforcing 55s timeout, per-user proxy/keys, and normalized schema."""
        cfg = settings or CrawlerSettings()
        platform = detect_platform(url)
        key = self._norm_url(url)

        if not force:
            hit = self._cache.get(key)
            if hit:
                ts, data = hit
                if time.monotonic() - ts < self._ttl:
                    self._cache.move_to_end(key)
                    return data
                del self._cache[key]

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self._execute_native, url, platform, cfg)
            try:
                result = future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                result = normalize_row(
                    url=url,
                    platform=platform,
                    ok=False,
                    error=f"Crawl execution timed out after {int(timeout)}s",
                )
            except Exception as exc:
                result = normalize_row(
                    url=url,
                    platform=platform,
                    ok=False,
                    error=_sanitize_error(exc, [cfg.crawl_api_key or "", cfg.proxy_url or ""]),
                )

        if not result.get("ok") and cfg.crawl_api_url:
            fallback = self._legacy_crawl(url, cfg)
            if fallback.get("ok"):
                result = fallback

        if result.get("ok"):
            self._cache[key] = (time.monotonic(), result)
            self._cache.move_to_end(key)
            while len(self._cache) > self._max_cache:
                self._cache.popitem(last=False)

        return result
