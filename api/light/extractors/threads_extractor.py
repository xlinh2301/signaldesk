"""
Threads crawler — no login, no token required.
Uses curl_cffi to impersonate Chrome and parse the post's own JSON object out of
the server-rendered page (mirrors facebook_extractor.py's technique).

Anchored extraction: the page embeds MANY objects shaped like the post's media
object (the post itself, plus every reply rendered on the same page), each
carrying its own like_count/text_post_app_info. A blind regex/first-match for
"like_count" picks up whichever object happens to appear first, which is not
reliably the target post (confirmed via direct testing — see design.md
"Anchored JSON extraction"). We instead walk the parsed JSON looking for the
object whose `code` equals the URL's shortcode.
"""
from __future__ import annotations
import json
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
class ThreadsMetadata:
    url:           str
    id:            Optional[str]  = None
    caption:       Optional[str]  = None
    author_name:   Optional[str]  = None
    like:          Optional[int]  = None
    comment:       Optional[int]  = None  # direct_reply_count
    share:         Optional[int]  = None  # repost_count
    quote_count:   Optional[int]  = None
    source_engine: str            = "curl_cffi_nologin"
    crawled_at:    int            = field(default_factory=lambda: int(time.time()))

    def to_dict(self) -> dict:
        import dataclasses
        return dataclasses.asdict(self)


_SHORTCODE_RE = re.compile(r"/post/([A-Za-z0-9_-]+)")
_SCRIPT_JSON_RE = re.compile(
    r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', re.DOTALL
)
_OG_DESCRIPTION_RE = re.compile(r'<meta property="og:description" content="([^"]+)"')
_PROFILE_DESCRIPTION_RE = re.compile(
    r'^([\d,.]+[KMBkmb]?)\s+Followers\s*[••]\s*([\d,.]+[KMBkmb]?)\s+Threads', re.I
)


def _parse_abbrev(s: str) -> Optional[int]:
    """Convert '3.4K', '41K', '687' → int."""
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


def _extract_shortcode(url: str) -> Optional[str]:
    m = _SHORTCODE_RE.search(url)
    return m.group(1) if m else None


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


def _find_by_match(obj: Any, required_keys: tuple[str, ...], match_key: str, match_value: str) -> Optional[dict]:
    """Recursively search parsed JSON for the dict whose `match_key` equals
    `match_value` and which carries every key in `required_keys` — i.e. the
    ONE object anchored to the thing we're looking for (a post by shortcode, a
    profile by username), not some other object on the same page that happens
    to share a field name (a reply's like_count, another user's stats)."""
    if isinstance(obj, dict):
        if obj.get(match_key) == match_value and all(k in obj for k in required_keys):
            return obj
        for v in obj.values():
            found = _find_by_match(v, required_keys, match_key, match_value)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _find_by_match(item, required_keys, match_key, match_value)
            if found is not None:
                return found
    return None


def _find_post_media(obj: Any, shortcode: str) -> Optional[dict]:
    return _find_by_match(obj, ("like_count",), "code", shortcode)


def _find_profile_user(obj: Any, username: str) -> Optional[dict]:
    return _find_by_match(obj, ("is_verified",), "username", username)


def _collect_user_posts(obj: Any, username: str, out: list[dict]) -> None:
    """Gather every post dict authored by `username` on a profile page.

    Unlike _find_by_match (which stops at the first match), a profile page
    carries several of the owner's posts plus replies from OTHER users — all
    shaped alike (like_count + code). The `user.username == owner` check is
    what keeps someone else's reply out of the owner's post list, the same
    anchoring idea applied to a collection instead of a single object.
    """
    if isinstance(obj, dict):
        if (
            "like_count" in obj
            and obj.get("code")
            and isinstance(obj.get("user"), dict)
            and obj["user"].get("username") == username
        ):
            out.append(obj)
        for v in obj.values():
            _collect_user_posts(v, username, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_user_posts(item, username, out)


def _post_summary(p: dict) -> dict:
    cap = p.get("caption")
    caption = cap.get("text") if isinstance(cap, dict) else (cap if isinstance(cap, str) else None)
    code = p.get("code")
    # comment/share are NOT on the profile-listing post objects — only
    # like_count is (verified live: they come back None). They live on the
    # individual post page (extract()), so leave them None here rather than
    # reporting a false 0 the model would quote as "0 comments".
    reply = p.get("direct_reply_count")
    reposts = None
    if p.get("repost_count") is not None or p.get("quote_count") is not None:
        reposts = (p.get("repost_count") or 0) + (p.get("quote_count") or 0)
    return {
        "url": f"https://www.threads.com/@{p['user']['username']}/post/{code}" if code else None,
        "code": code,
        "caption": caption,
        "like": p.get("like_count"),
        "comment": reply,     # None on profile listing; crawl the post URL for it
        "share": reposts,     # None on profile listing; = repost + quote on the post page
        "taken_at": p.get("taken_at"),
    }


def get_profile_posts(handle: str, limit: int = 12, timeout: float = 20.0,
                      proxy: Optional[str] = None) -> list[dict]:
    """Recent posts for a public handle, newest first — like/comment/share +
    caption + taken_at, so the model can average recent engagement the way it
    does for TikTok. Returns [] on a private/missing profile or a fetch
    failure; the profile stats are still useful without it."""
    handle = handle.lstrip("@")
    try:
        html = _fetch_html(f"https://www.threads.com/@{handle}", timeout, proxy)
    except Exception:  # noqa: BLE001
        return []

    posts: list[dict] = []
    seen: set[str] = set()
    for script in _SCRIPT_JSON_RE.findall(html):
        if handle not in script:
            continue
        try:
            data = json.loads(script)
        except (json.JSONDecodeError, ValueError):
            continue
        found: list[dict] = []
        _collect_user_posts(data, handle, found)
        for p in found:
            code = p.get("code")
            if code and code not in seen:
                seen.add(code)
                posts.append(p)

    posts.sort(key=lambda p: p.get("taken_at") or 0, reverse=True)
    return [_post_summary(p) for p in posts[:limit]]


def extract(url: str, timeout: float = 25.0, proxy: Optional[str] = None) -> ThreadsMetadata:
    shortcode = _extract_shortcode(url)
    if not shortcode:
        return ThreadsMetadata(url=url)

    html = _fetch_html(url, timeout, proxy)
    scripts = _SCRIPT_JSON_RE.findall(html)

    media: Optional[dict] = None
    for script in scripts:
        if shortcode not in script:
            continue
        try:
            data = json.loads(script)
        except (json.JSONDecodeError, ValueError):
            continue
        media = _find_post_media(data, shortcode)
        if media is not None:
            break

    if media is None:
        return ThreadsMetadata(url=url, id=shortcode)

    text_post_app_info = media.get("text_post_app_info") or {}
    caption_obj = media.get("caption") or {}
    user = media.get("user") or {}

    return ThreadsMetadata(
        url=url,
        id=shortcode,
        caption=caption_obj.get("text"),
        author_name=user.get("username"),
        like=media.get("like_count"),
        comment=text_post_app_info.get("direct_reply_count"),
        share=text_post_app_info.get("repost_count"),
        quote_count=text_post_app_info.get("quote_count"),
    )


def get_profile_stats(handle: str, timeout: float = 20.0, proxy: Optional[str] = None) -> dict:
    """Full profile info for a public handle via anchored JSON extraction (same
    technique as extract(), anchored on `username` instead of a post shortcode)
    — exposes far more than og:description alone: exact (non-abbreviated)
    follower_count, full_name, biography, is_verified, is_private,
    profile_pic_url, and bio_links (external links in bio). Threads does not
    expose a following count anywhere on this page (logged-out or not)."""
    handle = handle.lstrip("@")
    url = f"https://www.threads.com/@{handle}"
    html = _fetch_html(url, timeout, proxy)

    scripts = _SCRIPT_JSON_RE.findall(html)
    user: Optional[dict] = None
    for script in scripts:
        if handle not in script:
            continue
        try:
            data = json.loads(script)
        except (json.JSONDecodeError, ValueError):
            continue
        user = _find_profile_user(data, handle)
        if user is not None:
            break

    if user is None:
        # Fall back to the coarser og:description (follower/post count only) —
        # covers the case where the richer JSON blob isn't present for some
        # page variant, rather than failing outright.
        m = _OG_DESCRIPTION_RE.search(html)
        if not m:
            return {"handle": handle, "found": False}
        import html as html_module
        description = html_module.unescape(m.group(1))
        pm = _PROFILE_DESCRIPTION_RE.match(description)
        if not pm:
            return {"handle": handle, "found": False}
        return {
            "handle": handle,
            "found": True,
            "follower_count": _parse_abbrev(pm.group(1)),
            "post_count": _parse_abbrev(pm.group(2)),
        }

    # post_count isn't on the user JSON object itself — it's only in
    # og:description ("{N} Threads"), so pull it from there too.
    post_count = None
    dm = _OG_DESCRIPTION_RE.search(html)
    if dm:
        import html as html_module
        pm2 = _PROFILE_DESCRIPTION_RE.match(html_module.unescape(dm.group(1)))
        if pm2:
            post_count = _parse_abbrev(pm2.group(2))

    return {
        "handle": handle,
        "found": True,
        "full_name": user.get("full_name"),
        "biography": user.get("biography"),
        "follower_count": user.get("follower_count"),
        "post_count": post_count,
        "is_verified": user.get("is_verified"),
        "is_private": user.get("text_post_app_is_private"),
        "profile_pic_url": user.get("profile_pic_url"),
        "bio_links": [l.get("url") for l in (user.get("bio_links") or []) if l.get("url")],
    }
