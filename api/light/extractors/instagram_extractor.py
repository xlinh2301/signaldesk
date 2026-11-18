"""
Instagram crawler — no login, no token required.
Uses curl_cffi to impersonate Chrome and parse metrics out of the server-rendered
`og:description`/`og:url`/`og:video` meta tags (same family of technique as
facebook_extractor.py, adapted to Instagram's specific og:description format).

Validated against real, currently-live public posts (not guessed shortcodes):
  "19K likes, 190 comments - topiasupply on January 19, 2026: \"caption…\""
  "46 likes, 4 comments - advertiserreview on April 22, 2026: \"caption…\""
  "brandbloom360 on March 9, 2026: \"caption…\""  (likes/comments hidden by author)
Like/comment counts are therefore optional in the format, not always present —
extraction must tolerate their absence rather than requiring a fixed shape.
A guessed/nonexistent shortcode returns Instagram's generic app-shell page
(title "Instagram", no og:description at all) rather than a 404 — treat a
missing og:description as "not found", not as a parse bug.
"""
from __future__ import annotations
import html as html_module
import re
import time
from dataclasses import dataclass, field
from typing import Any, Optional

try:
    from curl_cffi import requests as cf_requests
    HAS_CURL_CFFI = True
except ImportError:
    import httpx
    HAS_CURL_CFFI = False


@dataclass
class InstagramMetadata:
    url:           str
    id:            Optional[str]  = None
    post_type:     Optional[str]  = None  # "photo" | "video" | "carousel"
    caption:       Optional[str]  = None
    author_name:   Optional[str]  = None
    like:          Optional[int]  = None
    comment:       Optional[int]  = None
    view:          Optional[int]  = None
    thumbnail:     Optional[str]  = None
    source_engine: str            = "curl_cffi_nologin"
    crawled_at:    int            = field(default_factory=lambda: int(time.time()))

    def to_dict(self) -> dict:
        import dataclasses
        return dataclasses.asdict(self)


def _fetch_html(url: str, timeout: float, proxy: Optional[str]) -> str:
    headers = {
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    if HAS_CURL_CFFI:
        kwargs: dict[str, Any] = dict(
            impersonate="chrome120", timeout=timeout, allow_redirects=True, headers=headers
        )
        if proxy:
            kwargs["proxies"] = {"http": proxy, "https": proxy}
        resp = cf_requests.get(url, **kwargs)
    else:
        kwargs = dict(
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
                **headers,
            },
            timeout=timeout,
            follow_redirects=True,
        )
        if proxy:
            kwargs["proxy"] = proxy
        resp = httpx.get(url, **kwargs)
    resp.raise_for_status()
    return resp.text


def _parse_abbrev(s: str) -> Optional[int]:
    """Convert '2.3M', '41K', '19K', '687' → int."""
    s = s.replace(",", "").strip()
    m = re.match(r'^([\d.]+)([KMBkmb]?)$', s)
    if not m:
        return None
    n = float(m.group(1))
    suf = m.group(2).upper()
    if suf == 'K':
        n *= 1_000
    elif suf == 'M':
        n *= 1_000_000
    elif suf == 'B':
        n *= 1_000_000_000
    return int(n)


_META_RE = lambda prop: re.compile(rf'<meta property="{prop}" content="([^"]+)"')
_OG_DESCRIPTION_RE = _META_RE("og:description")
_OG_VIDEO_RE = _META_RE("og:video")
_OG_URL_RE = _META_RE("og:url")
_OG_IMAGE_RE = _META_RE("og:image")

_DESCRIPTION_RE = re.compile(
    r'^(?:(?P<likes>[\d,.]+[KMBkmb]?)\s+likes?'
    r'(?:,\s*(?P<comments>[\d,.]+[KMBkmb]?)\s+comments?)?\s*-\s*)?'
    # The ": "caption"" suffix is OPTIONAL — a post with zero likes/comments
    # AND no caption text produces a bare "{N} likes, {N} comments - {author}
    # on {date}" with no colon at all (confirmed live: real post
    # DSxEUrXjX4d). Without this, likes/comments/author on such a post would
    # be silently lost even though they parsed fine.
    r'(?P<author>\S+)\s+on\s+(?P<date>[^:]+?)(?::\s*(?P<caption>.*))?$',
    re.DOTALL,
)
_AUTHOR_FROM_URL_RE = re.compile(r'instagram\.com/([^/]+)/(?:p|reel)/')
_VIEWS_RE = re.compile(r'([\d,.]+[KMBkmb]?)\s+views?', re.I)


def extract(url: str, timeout: float = 25.0, proxy: Optional[str] = None) -> InstagramMetadata:
    html_text = _fetch_html(url, timeout, proxy)

    m = _OG_DESCRIPTION_RE.search(html_text)
    if not m:
        return InstagramMetadata(url=url)

    description = html_module.unescape(m.group(1))
    dm = _DESCRIPTION_RE.match(description)

    like = comment = None
    author_name = None
    caption = description

    if dm:
        if dm.group("likes"):
            like = _parse_abbrev(dm.group("likes"))
        if dm.group("comments"):
            comment = _parse_abbrev(dm.group("comments"))
        author_name = dm.group("author")
        caption = dm.group("caption")
        if caption is not None:
            caption = caption.strip()
            if caption.startswith('"'):
                caption = caption[1:]
            caption = re.sub(r'"\.?\s*$', '', caption)

    url_m = _OG_URL_RE.search(html_text)
    canonical_url = html_module.unescape(url_m.group(1)) if url_m else url
    author_m = _AUTHOR_FROM_URL_RE.search(canonical_url)
    if author_m:
        author_name = author_m.group(1)

    # og:video is NOT present on real, live Reel pages when logged out
    # (confirmed live — a genuine /reel/ URL had no og:video meta tag at
    # all), so it can't be trusted as the video signal. The URL path itself
    # is 100% reliable: Instagram's own routing already tells us this is a
    # reel/video post.
    is_video = "/reel/" in canonical_url.lower() or bool(_OG_VIDEO_RE.search(html_text))
    image_m = _OG_IMAGE_RE.search(html_text)
    is_carousel = bool(image_m and "CAROUSEL" in image_m.group(1).upper())
    post_type = "video" if is_video else ("carousel" if is_carousel else "photo")

    # View count is NOT exposed in og:description for reels either (confirmed
    # live — no "views" text anywhere in the description of a real reel with
    # 6,273 likes), same private-API-only ceiling as repost/share counts.
    # Kept as a best-effort match in case some post shape does include it,
    # but expect it to stay None for reels in practice.
    view = None
    if is_video:
        vm = _VIEWS_RE.search(description)
        if vm:
            view = _parse_abbrev(vm.group(1))

    shortcode_m = re.search(r'/(?:p|reel)/([A-Za-z0-9_-]+)/', canonical_url)

    return InstagramMetadata(
        url=url,
        id=shortcode_m.group(1) if shortcode_m else None,
        post_type=post_type,
        caption=caption,
        author_name=author_name,
        like=like,
        comment=comment,
        view=view,
        thumbnail=html_module.unescape(image_m.group(1)) if image_m else None,
    )


def get_profile_stats(handle: str, timeout: float = 20.0, proxy: Optional[str] = None) -> dict:
    """Profile info for a public handle via og-tag parsing. NOTE: unlike
    Threads (which exposes a full JSON user object even logged-out — see
    threads_extractor.get_profile_stats), Instagram's logged-out profile page
    carries NO biography/is_verified/is_private/external_url anywhere in the
    HTML (confirmed by direct inspection — zero occurrences of those field
    names). full_name/avatar are the only extras available beyond the raw
    counts; bio/verified are private-API-only, same ceiling as the
    repost/share-count limitation on posts."""
    url = f"https://www.instagram.com/{handle}/"
    html_text = _fetch_html(url, timeout, proxy)

    m = _OG_DESCRIPTION_RE.search(html_text)
    if not m:
        return {"handle": handle, "found": False}

    description = html_module.unescape(m.group(1))
    fm = re.match(
        r'^([\d,.]+[KMBkmb]?)\s+Followers,\s*([\d,.]+[KMBkmb]?)\s+Following,\s*([\d,.]+[KMBkmb]?)\s+Posts',
        description,
    )
    if not fm:
        return {"handle": handle, "found": False}

    title_m = _META_RE("og:title").search(html_text)
    full_name = None
    if title_m:
        title = html_module.unescape(title_m.group(1))
        tm = re.match(r'^(.*?)\s*\(@', title)
        full_name = tm.group(1).strip() if tm else None

    avatar_m = _OG_IMAGE_RE.search(html_text)

    return {
        "handle": handle,
        "found": True,
        "full_name": full_name,
        "avatar_url": html_module.unescape(avatar_m.group(1)) if avatar_m else None,
        "follower_count": _parse_abbrev(fm.group(1)),
        "following_count": _parse_abbrev(fm.group(2)),
        "post_count": _parse_abbrev(fm.group(3)),
    }
