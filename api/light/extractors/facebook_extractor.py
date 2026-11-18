"""
Facebook crawler — no login, no token required.
Uses curl_cffi to impersonate Chrome and parse JSON from server-rendered HTML.

Strategy for reels/videos:
  1. Fetch original URL (may be /reel/ feed page)
  2. Extract canonical /videos/ URL from og:url and re-fetch (has full metrics)
  3. Parse metrics from canonical page
"""
from __future__ import annotations
import json
import re
import time
from dataclasses import dataclass, field
from typing import Optional

try:
    from curl_cffi import requests as cf_requests
    HAS_CURL_CFFI = True
except ImportError:
    import httpx
    HAS_CURL_CFFI = False



@dataclass
class FacebookMetadata:
    url:           str
    id:            Optional[str]  = None
    post_type:     Optional[str]  = None
    caption:       Optional[str]  = None
    author_name:   Optional[str]  = None
    like:          Optional[int]  = None
    comment:       Optional[int]  = None
    share:         Optional[int]  = None
    view:          Optional[int]  = None
    duration:      Optional[int]  = None
    create_time:   Optional[int]  = None
    permalink:     Optional[str]  = None
    thumbnail:     Optional[str]  = None
    source_engine: str            = "curl_cffi_nologin"
    crawled_at:    int            = field(default_factory=lambda: int(time.time()))

    def to_dict(self) -> dict:
        import dataclasses
        return dataclasses.asdict(self)


def _fb_proxy() -> Optional[str]:
    """Residential proxy URL for Facebook fetches. Datacenter IPs (Fly.io, AWS…)
    get served a login/consent wall instead of real content, so a residential
    proxy is required in production. Configure via FB_PROXY (preferred) or the
    standard HTTPS_PROXY/HTTP_PROXY env vars."""
    import os
    return os.environ.get("FB_PROXY") or os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or None


def _fb_cookie() -> Optional[str]:
    """Optional Facebook cookie string (e.g. 'c_user=...; xs=...') to bypass the
    logged-out wall. Configure via FB_COOKIE env var."""
    import os
    return os.environ.get("FB_COOKIE") or None


# Social-crawler UAs. These bots run from datacenters by nature, so Facebook
# serves them the full public page (metrics included) regardless of source IP.
# Tried in order on login-wall: Chrome → each UA below until one succeeds.
_BOT_UA = "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)"
_GOOGLEBOT_UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
_BINGBOT_UA = "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)"
_DUCKDUCKBOT_UA = "DuckDuckBot/1.0; (+http://duckduckgo.com/duckduckbot.html)"
_APPLEBOT_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/13.1.1 Safari/605.1.15 (Applebot/0.1; +http://www.apple.com/go/applebot)"

# Ordered fallback list — each proved to return full parseable HTML (780k+)
_FALLBACK_UAS = [_BOT_UA, _GOOGLEBOT_UA, _BINGBOT_UA, _DUCKDUCKBOT_UA, _APPLEBOT_UA]


def _fetch_html(url: str, timeout: float = 20.0, ua: Optional[str] = None,
                proxy: Optional[str] = None) -> str:
    headers = {
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    if ua:
        headers["User-Agent"] = ua
    cookie = _fb_cookie()
    if cookie:
        headers["Cookie"] = cookie
    if proxy is None:
        proxy = _fb_proxy()
    if HAS_CURL_CFFI:
        kwargs = dict(impersonate="chrome120", timeout=timeout,
                      allow_redirects=True, headers=headers)
        if proxy:
            kwargs["proxies"] = {"http": proxy, "https": proxy}
        resp = cf_requests.get(url, **kwargs)
    else:
        kwargs = dict(headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
            **headers,
        }, timeout=timeout, follow_redirects=True)
        if proxy:
            kwargs["proxy"] = proxy
        resp = httpx.get(url, **kwargs)
    resp.raise_for_status()
    text = resp.text
    # `\udc90`-style lone surrogates observed live match EXACTLY what Python's
    # `errors="surrogateescape"` produces for a raw, invalid-on-its-own UTF-8
    # byte (0xDC00 + byte value) — i.e. the corruption happens at THIS decode
    # step, when curl_cffi/httpx turns Facebook's response bytes into text and
    # hits a malformed multi-byte sequence (Facebook's own backend has been
    # observed truncating UTF-8 chars mid-stream for some posts). Sanitize
    # HERE, at the single point all HTML text enters the module, so every
    # downstream regex (JSON message.text, og:description, og:title, author
    # fallback — whichever one a given post happens to route through) already
    # operates on surrogate-free text, instead of patching each consumer.
    return _sanitize_text(text) or text


def _decode_json_str(s: str) -> str:
    """Decode JSON unicode escapes like \\u00f5 → õ.

    Facebook's own embedded JSON occasionally contains a LONE (unpaired)
    UTF-16 surrogate escape — e.g. a `\\udc90` with no matching high surrogate
    before it, likely from a serialization bug on Facebook's side for some
    emoji/ZWJ sequences. Python's `json.loads` does not reject this (JSON's
    string grammar allows any \\uXXXX escape), so it silently produces a
    Python str containing an actual lone-surrogate codepoint — which mojibakes
    or crashes downstream the moment anything tries to UTF-8 encode it (JSON
    responses, DB writes). Sanitize by round-tripping through UTF-8 with
    errors="replace": this drops ONLY the unencodable lone surrogates
    (replaced with U+FFFD) while leaving valid text — including real emoji,
    which decode as proper (paired, encodable) codepoints — untouched."""
    try:
        decoded = json.loads(f'"{s}"')
    except Exception:
        return s
    return _sanitize_text(decoded) or decoded


def _sanitize_text(s: Optional[str]) -> Optional[str]:
    """Strip lone (unpaired) UTF-16 surrogate codepoints from *s*, if any.

    A lone surrogate can end up in a Python str via json.loads() on a
    malformed `\\uXXXX` escape (see _decode_json_str), OR from a raw byte in
    Facebook's own HTTP response body that curl_cffi/httpx decoded with a
    permissive error handler — either way, the string becomes unencodable to
    UTF-8 downstream (API responses, DB writes). Round-tripping through UTF-8
    with errors="replace" drops ONLY the unencodable lone surrogates (as
    U+FFFD) while leaving all valid text — including real emoji surrogate
    PAIRS, which are already valid/encodable — untouched."""
    if s is None:
        return None
    return s.encode("utf-8", "replace").decode("utf-8")


def _parse_abbrev(s: str) -> Optional[int]:
    """Convert '2.3M', '41K', '2.1K', '687' → int."""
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


def _get_canonical(html: str) -> Optional[str]:
    """Extract og:url — for reels this points to the /videos/ canonical page."""
    m = re.search(r'<meta property="og:url" content="([^"]+)"', html)
    return m.group(1) if m else None


def _parse_og_title(html: str) -> tuple[Optional[int], Optional[int]]:
    """
    Parse og:title like '2.3M views · 41K reactions | Title | Author'.
    Returns (views, reactions).
    """
    m = re.search(r'<meta property="og:title" content="([^"]+)"', html)
    if not m:
        return None, None
    title = m.group(1)
    # unescape &#xb7; etc
    title = re.sub(r'&#x[0-9a-fA-F]+;', '·', title)
    title = re.sub(r'&#\d+;', '', title)

    views = None
    vm = re.search(r'([\d.,]+[KMBkmb]?)\s*views?', title, re.I)
    if vm:
        views = _parse_abbrev(vm.group(1))

    reactions = None
    rm = re.search(r'([\d.,]+[KMBkmb]?)\s*reactions?', title, re.I)
    if rm:
        reactions = _parse_abbrev(rm.group(1))

    return views, reactions


def _parse_og_description(html: str) -> Optional[str]:
    m = re.search(r'<meta property="og:description" content="([^"]+)"', html)
    if m:
        return m.group(1)
    m = re.search(r'<meta name="description" content="([^"]+)"', html)
    return m.group(1) if m else None


def _extract_video_id_from_url(url: str) -> Optional[str]:
    """Extract the numeric video/reel ID from a Facebook URL.
    Requires the ID to be purely numeric and end at a path boundary — prevents
    matching leading digits of alphanumeric share codes like '17tAJSC6SH'."""
    for pattern in [
        r'/reel(?:s)?/(\d+)(?:[/?#]|$)',
        r'/videos?/(?:[^/]+/)*(\d+)(?:[/?#]|$)',
        r'/watch[/?].*?v=(\d+)',
        r'/share/[vr]/(\d+)(?:[/?#]|$)',
        r'story_fbid=(\d+)',
    ]:
        m = re.search(pattern, url)
        if m:
            return m.group(1)
    return None


def _extract_post_id_from_url(url: str) -> Optional[str]:
    """Extract the numeric post ID from a `/posts/{id}` or `/permalink/{id}` URL.
    Used to scope the reaction-count lookup to the exact target post (see
    _find_reaction_count_by_post_id) — distinct from _extract_video_id_from_url,
    which only matches video/reel-shaped paths."""
    m = re.search(r'/posts/(\d+)(?:[/?#]|$)', url)
    if m:
        return m.group(1)
    m = re.search(r'/permalink/(\d+)(?:[/?#]|$)', url)
    if m:
        return m.group(1)
    return None


def _find_reaction_count_by_post_id(html: str, post_id: str) -> Optional[int]:
    """Return the like/reaction count for the EXACT target post, including a
    genuine 0.

    The generic scan below (`"reaction_count":{"count":(\\d+)` with a `val > 0`
    guard) exists to skip decoy zero-count blocks for unrelated entities
    elsewhere on the page — but that guard also hides a post's OWN count when
    it is genuinely 0, leaving `like=None` forever instead of `like=0`. Anchor
    the search to this post's own `subscription_target_id` (Facebook emits the
    post's reaction_count in the same JSON fragment, immediately after its
    subscription_target_id — confirmed against real crawled samples) so a
    real 0 is trusted, without loosening the guard for the unrelated case."""
    # NOTE: use `.{0,600}?` (any char), NOT `[^}]{0,600}?` — a naive "don't
    # cross an object boundary" class fails here because Facebook's own JSON
    # embeds nested objects (e.g. `"important_reactors":{"nodes":[]}`) between
    # subscription_target_id and reaction_count, and `[^}]` cannot cross the
    # nested object's OWN closing brace even though it's not our boundary.
    m = re.search(
        r'"subscription_target_id"\s*:\s*"' + re.escape(post_id) + r'"'
        r'.{0,600}?"reaction_count"\s*:\s*\{\s*"count"\s*:\s*(\d+)',
        html,
    )
    return int(m.group(1)) if m else None


def _find_share_comment_by_video_id(html: str, video_id: str) -> tuple[Optional[int], Optional[int]]:
    """
    Locate the exact share and comment counts for a specific video/reel.

    Structure in the HTML:
      "feedback":{"total_comment_count":N,...,"share_count_reduced":"X"},
      "post_id":"...","tracking":"{\"top_level_post_id\":\"<video_id>\",...}"

    The video_id appears in the tracking field which is ~100 chars AFTER share_count_reduced.
    """
    def _comments_before(start: int) -> Optional[int]:
        c = None
        for mc in re.finditer(r'"total_comment_count"\s*:\s*(\d+)',
                              html[max(0, start - 2000): start]):
            c = int(mc.group(1))  # keep iterating → last = closest to share
        return c

    # Precise pass: a feed page lists several reels, each with its own
    # share_count_reduced followed (~48 chars) by tracking.top_level_post_id.
    # Bind to the block whose tracking id IS this video — never a neighbour's
    # count (a loose "id appears nearby" test can grab the wrong reel, e.g. a 0).
    for m in re.finditer(r'"share_count_reduced"\s*:\s*"([^"]+)"', html):
        fwd = html[m.end(): m.end() + 400]
        owned = any(video_id in fwd[am.end(): am.end() + 60]
                    for am in re.finditer(r'top_level_post_id', fwd))
        if owned:
            return _parse_abbrev(m.group(1)), _comments_before(m.start())

    # Fallback: looser heuristic (video_id anywhere in the forward window).
    for m in re.finditer(r'"share_count_reduced"\s*:\s*"([^"]+)"', html):
        if video_id in html[m.end(): m.end() + 400]:
            return _parse_abbrev(m.group(1)), _comments_before(m.start())

    return None, None


def _find_duration_by_video_id(html: str, video_id: str) -> Optional[int]:
    """Locate playable_duration (seconds) for a specific video/reel — the target
    video's own numeric id appears within ~300 chars BEFORE its duration field;
    a page can list several related videos, each with their own duration."""
    for m in re.finditer(r'"playable_duration"\s*:\s*(\d+)', html):
        window = html[max(0, m.start() - 300): m.start()]
        if video_id in window:
            return int(m.group(1))
    for m in re.finditer(r'"playable_duration_in_ms"\s*:\s*(\d+)', html):
        window = html[max(0, m.start() - 300): m.start()]
        if video_id in window:
            return round(int(m.group(1)) / 1000)
    return None


def _parse_metrics(html: str, target_url: str = "") -> dict:
    scripts = re.findall(
        r'<script[^>]*type="application/json"[^>]*>(.*?)</script>',
        html, re.DOTALL
    )

    reactions = None
    comments  = None
    shares    = None
    views     = None
    caption   = None
    author    = None
    post_id   = None
    thumbnail = None
    create_ts = None
    duration  = None

    # ── Target-specific metrics (for reels/videos shown inside a feed page) ────
    # share_count_reduced and total_comment_count for the exact target video
    video_id = _extract_video_id_from_url(target_url)
    if video_id:
        shares, comments = _find_share_comment_by_video_id(html, video_id)
        duration = _find_duration_by_video_id(html, video_id)

    # Reactions scoped to the exact target post — trusts a genuine 0 (see
    # _find_reaction_count_by_post_id docstring). Falls through to the loose
    # scan below (which requires val > 0) if the post ID can't be matched.
    post_id_for_scope = _extract_post_id_from_url(target_url)
    if post_id_for_scope is None:
        # pfbid-style URLs (`/posts/pfbid...`) have no numeric ID in the URL
        # itself — Facebook resolves pfbid to a numeric post_id server-side
        # and embeds it in the page's own JSON, so fall back to that.
        m = re.search(r'"post_id"\s*:\s*"(\d+)"', html)
        if m:
            post_id_for_scope = m.group(1)
    if post_id_for_scope:
        reactions = _find_reaction_count_by_post_id(html, post_id_for_scope)

    # ── Scan all JSON script blocks ────────────────────────────────────────────
    for s in scripts:
        # Reactions — first non-null occurrence
        if reactions is None:
            for m in re.finditer(r'"reaction_count"\s*:\s*\{[^}]*?"count"\s*:\s*(\d+)', s):
                val = int(m.group(1))
                if val > 0:
                    reactions = val
                    break

        # Comments — group posts use comment_rendering_instance
        if comments is None:
            m = re.search(r'"comment_rendering_instance"\s*:\s*\{"comments"\s*:\s*\{"total_count"\s*:\s*(\d+)', s)
            if m:
                comments = int(m.group(1))

        if comments is None:
            for m in re.finditer(r'"total_comment_count"\s*:\s*(\d+)', s):
                val = int(m.group(1))
                if val > 0:
                    comments = val
                    break

        # Shares — share_count.count covers group/photo posts (allows 0)
        if shares is None:
            m = re.search(r'"share_count"\s*:\s*\{"count"\s*:\s*(\d+)', s)
            if m:
                shares = int(m.group(1))

        if shares is None:
            for m in re.finditer(r'"share_count_reduced"\s*:\s*"([^"]+)"', s):
                val = _parse_abbrev(m.group(1))
                if val is not None:
                    shares = val
                    break

        if shares is None:
            for m in re.finditer(r'"share_count"\s*:\s*\{[^}]*?"count"\s*:\s*(\d+)', s):
                shares = int(m.group(1))
                break

        # Video views — play_count is what Facebook shows to users; video_view_count is a different metric
        if views is None:
            for m in re.finditer(r'"play_count"\s*:\s*(\d+)', s):
                val = int(m.group(1))
                if val > 0:
                    views = val
                    break
        if views is None:
            for m in re.finditer(r'"video_view_count"\s*:\s*(\d+)', s):
                val = int(m.group(1))
                if val > 0:
                    views = val
                    break

        # Caption/message text — longest wins
        for m in re.finditer(r'"message"\s*:\s*\{\s*"text"\s*:\s*"((?:[^"\\]|\\.){10,})"', s):
            txt = _decode_json_str(m.group(1))
            if caption is None or len(txt) > len(caption):
                caption = txt

        # Author name
        if author is None:
            for m in re.finditer(r'"__typename"\s*:\s*"(?:User|Page|Group)"[^}]{0,200}"name"\s*:\s*"([^"]{1,80})"', s, re.DOTALL):
                candidate = _decode_json_str(m.group(1))
                if not any(x in candidate for x in ["Bundle", "Worker", "Module", "Script", "Impl", "React"]):
                    author = candidate
                    break

        # Post ID
        if post_id is None:
            for m in re.finditer(r'"subscription_target_id"\s*:\s*"(\d+)"', s):
                post_id = m.group(1)
                break
        if post_id is None:
            for m in re.finditer(r'"story_id"\s*:\s*"(\d+)"', s):
                post_id = m.group(1)
                break

        # Thumbnail
        if thumbnail is None:
            for m in re.finditer(r'"uri"\s*:\s*"(https://[^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', s):
                thumbnail = m.group(1)
                break

        # Created time
        if create_ts is None:
            for m in re.finditer(r'"creation_time"\s*:\s*(\d{10})', s):
                create_ts = int(m.group(1))
                break

        # Video duration (seconds) — playable_duration is already in whole seconds;
        # playable_duration_in_ms is the sub-second-precision fallback.
        if duration is None:
            m = re.search(r'"playable_duration"\s*:\s*(\d+)', s)
            if m and int(m.group(1)) > 0:
                duration = int(m.group(1))
        if duration is None:
            m = re.search(r'"playable_duration_in_ms"\s*:\s*(\d+)', s)
            if m and int(m.group(1)) > 0:
                duration = round(int(m.group(1)) / 1000)

    # caption already decoded via _decode_json_str in the loop above

    # og:title as fallback only — JSON values (play_count, reaction_count) are more precise
    og_views, og_reactions = _parse_og_title(html)
    if views is None and og_views is not None:
        views = og_views
    if reactions is None and og_reactions is not None:
        reactions = og_reactions

    # og:description as caption fallback
    if not caption:
        caption = _parse_og_description(html)

    # Author from og:title last segment: "views · reactions | Title | Author"
    if not author:
        m = re.search(r'<meta property="og:title" content="([^"]+)"', html)
        if m:
            parts = [p.strip() for p in m.group(1).split('|')]
            if len(parts) >= 2:
                author = parts[-1]

    # Sanitize free-text fields regardless of which branch produced them
    # (JSON-escape decoding via _decode_json_str, the og:description meta
    # fallback, or the og:title author fallback) — a lone UTF-16 surrogate can
    # originate from a malformed byte in the raw HTTP response itself (not
    # just from \u escapes), so catch it here at the single exit point too.
    caption = _sanitize_text(caption)
    author = _sanitize_text(author)

    return {
        "id":          post_id,
        "like":        reactions,
        "comment":     comments,
        "share":       shares,
        "view":        views,
        "caption":     caption,
        "author_name": author,
        "thumbnail":   thumbnail,
        "create_time": create_ts,
        "duration":    duration,
    }


def _detect_type(url: str) -> str:
    if "/reel/" in url or "/reels/" in url:
        return "reel"
    if "/videos/" in url or "watch" in url:
        return "video"
    if "/share/v/" in url:
        return "video"
    if "/share/r/" in url:
        return "reel"
    if "/posts/" in url or "/share/p/" in url:
        return "post"
    if "/groups/" in url and "/permalink/" in url:
        return "post"
    if "/photo" in url:
        return "photo"
    return "post"


def _convert_id_id(url: str) -> Optional[str]:
    """
    Convert /PAGE_ID_POST_ID shorthand → /PAGE_ID/posts/POST_ID.
    e.g. facebook.com/105306384394373_1551039020364975
    """
    m = re.match(r'https?://(?:www\.)?facebook\.com/(\d+)_(\d+)/?$', url.split('?')[0].rstrip('/'))
    if m:
        return f"https://www.facebook.com/{m.group(1)}/posts/{m.group(2)}"
    return None


def _convert_story_php(url: str) -> Optional[str]:
    """
    Convert story.php?story_fbid=POST_ID&id=PAGE_ID → /PAGE_ID/posts/POST_ID.
    Facebook blocks story.php from datacenter IPs (returns login wall);
    the /PAGE_ID/posts/POST_ID format works without login.
    """
    if "story.php" not in url or "story_fbid" not in url:
        return None
    m_post = re.search(r"story_fbid=(\d+)", url)
    m_page = re.search(r"[?&]id=(\d+)", url)
    if m_post and m_page:
        return f"https://www.facebook.com/{m_page.group(1)}/posts/{m_post.group(1)}"
    return None


_FALLBACK_CHAIN_BUDGET = 40.0  # total wall-clock seconds across ALL recursive retries


def extract(url: str, timeout: float = 25.0, ua: Optional[str] = None,
            deadline: Optional[float] = None, proxy: Optional[str] = None) -> FacebookMetadata:
    # The UA fallback chain + canonical/reel re-fetches can recurse several
    # times, each with its own `timeout` — without an overall budget, a
    # pathological URL can take minutes (up to ~6 sequential UA attempts x
    # 25s) and stall a whole batch's concurrency slot. `deadline` is set once
    # on the outermost call and threaded through every recursive call below.
    if deadline is None:
        deadline = time.monotonic() + _FALLBACK_CHAIN_BUDGET
    elif time.monotonic() > deadline:
        raise RuntimeError("Facebook crawl vượt quá thời gian cho phép (đã thử nhiều User-Agent fallback)")

    # Strip URL fragment — fragments are client-side only; some shared links include #
    url = url.split('#')[0].strip()

    # PAGE_ID_POST_ID shorthand → /PAGE_ID/posts/POST_ID
    converted = _convert_id_id(url)
    if converted:
        url = converted

    # story.php?story_fbid=X&id=Y → /Y/posts/X (avoids login wall on datacenter IPs)
    converted = _convert_story_php(url)
    if converted:
        url = converted

    html = _fetch_html(url, timeout=timeout, ua=ua, proxy=proxy)

    # Detect login wall. When using a real-browser UA from a datacenter IP this
    # is expected — retry once as a social crawler (served the public page) before
    # giving up. `ua` is set on the retry, so we don't loop forever.
    def _walled() -> bool:
        if "login" in html[:2000].lower() and len(html) < 20000:
            return True
        return bool(re.search(r'og:title[^>]*content=["\']Log in or sign up', html[:3000], re.I))

    if _walled():
        # Walk the fallback UA chain: Chrome → facebookexternalhit → googlebot → bingbot → duckduckbot → applebot
        if ua is None:
            return extract(url, timeout=timeout, ua=_FALLBACK_UAS[0], deadline=deadline, proxy=proxy)
        if ua in _FALLBACK_UAS:
            idx = _FALLBACK_UAS.index(ua)
            if idx + 1 < len(_FALLBACK_UAS):
                return extract(url, timeout=timeout, ua=_FALLBACK_UAS[idx + 1], deadline=deadline, proxy=proxy)
        raise RuntimeError("Facebook yêu cầu đăng nhập để xem bài này")

    # For reels: the /reel/ URL returns a feed page where metrics for OTHER reels
    # are mixed in. We use two strategies:
    # 1. Parse share/comment from the feed page using video_id matching in tracking field
    # 2. Re-fetch canonical /videos/ URL for reactions and views (og:title is most accurate)
    is_reel_or_video = any(k in url for k in ["/reel/", "/reels/", "/share/r/", "/share/v/", "/videos/", "/video/"])
    # story.php and share/* are redirect/share URLs — follow canonical for better metrics
    is_story_php = "story.php" in url and "story_fbid" in url
    is_permalink_php = "permalink.php" in url and "story_fbid" in url
    is_share_p = "/share/p/" in url
    is_share = "/share/" in url
    canonical = _get_canonical(html)

    if (is_reel_or_video or is_story_php or is_share_p or is_permalink_php) and canonical and canonical.rstrip("/") != url.split("?")[0].rstrip("/"):
        is_video_canonical = any(k in canonical for k in ["/videos/", "/video/"])
        try:
            html2 = _fetch_html(canonical, timeout=timeout, ua=ua, proxy=proxy)
            if len(html2) > 10000:
                if is_reel_or_video and is_video_canonical:
                    # Merge: use canonical for reactions/views, original for share/comment (tracking match).
                    # For short-link URLs (/share/r/ALPHANUMERIC/) the original URL has no numeric
                    # video_id — fall back to the canonical URL's numeric ID for the feed-page search.
                    effective_target = url if _extract_video_id_from_url(url) else canonical
                    feed_metrics = _parse_metrics(html, target_url=effective_target)
                    canonical_metrics = _parse_metrics(html2, target_url=canonical)
                    if feed_metrics["share"] is not None:
                        canonical_metrics["share"] = feed_metrics["share"]
                    if feed_metrics["comment"] is not None:
                        canonical_metrics["comment"] = feed_metrics["comment"]
                    metrics = canonical_metrics
                else:
                    # story.php or other redirect: just use canonical page
                    metrics = _parse_metrics(html2, target_url=canonical)
            else:
                metrics = _parse_metrics(html, target_url=url)
        except Exception:
            metrics = _parse_metrics(html, target_url=url)
    elif (is_share or is_story_php or is_reel_or_video or is_permalink_php) and not canonical:
        # Datacenter login wall (og:url absent → no canonical): the logged-out HTML
        # still embeds story_fbid + page_id. Convert to /{page_id}/posts/{story_fbid}
        # and refetch with the social-crawler UA — verified to return the fully
        # populated post page (reactions/comments/views/caption) even from a
        # datacenter IP, with no proxy or login cookie required.
        m_fbid = re.search(r'story_fbid[=:"]+(\d+)', html)
        m_pid = re.search(r'"page_id"\s*:\s*"(\d+)"', html)
        if not m_pid:
            m_pid = re.search(r'[?&"]id[=:"]+(\d{12,20})', html)
        metrics = None
        if m_fbid and m_pid:
            fallback_url = f"https://www.facebook.com/{m_pid.group(1)}/posts/{m_fbid.group(1)}"
            try:
                html2 = _fetch_html(fallback_url, timeout=timeout, ua=_BOT_UA, proxy=proxy)
                if len(html2) > 10000:
                    metrics = _parse_metrics(html2, target_url=fallback_url)
                    # fallback /posts/ page exposes the reel canonical via hreflang.
                    # Fetch it to get share_count_reduced (not present in /posts/ JSON).
                    if metrics and metrics["share"] is None:
                        m_reel = re.search(
                            r'<link rel="alternate" hreflang="x-default" href="(https://www\.facebook\.com/reel/(\d+)/[^"]*)"',
                            html2,
                        )
                        if m_reel:
                            reel_url = m_reel.group(1)
                            reel_video_id = m_reel.group(2)
                            try:
                                html3 = _fetch_html(reel_url, timeout=timeout, ua=None, proxy=proxy)
                                if len(html3) > 10000:
                                    share, comment = _find_share_comment_by_video_id(html3, reel_video_id)
                                    if share is not None:
                                        metrics["share"] = share
                                    if comment is not None and metrics["comment"] is None:
                                        metrics["comment"] = comment
                            except Exception:
                                pass
            except Exception:
                metrics = None
        if metrics is None:
            metrics = _parse_metrics(html, target_url=url)
    else:
        metrics = _parse_metrics(html, target_url=url)

    # If nothing parsed (no metrics AND no caption), we were almost certainly
    # served a login/consent wall — common on datacenter IPs (Fly.io). Retry once
    # as a social crawler (Facebook serves it the public page even from a
    # datacenter IP); only then give up and report a real error.
    if (metrics["like"] is None and metrics["comment"] is None
            and metrics["share"] is None and metrics["view"] is None
            and not metrics["caption"]):
        if ua is None:
            return extract(url, timeout=timeout, ua=_BOT_UA, deadline=deadline, proxy=proxy)
        raise RuntimeError("Không lấy được dữ liệu từ Facebook (bài viết có thể đã bị xóa, ở chế độ riêng tư, hoặc Facebook chặn)")

    # Reels: view=0 with like>0 almost certainly means we parsed the wrong reel
    # from the feed page. Retry once using bot UA to force the canonical page.
    if (is_reel_or_video and ua is None
            and (metrics["view"] is None or metrics["view"] == 0)
            and metrics["like"] is not None and metrics["like"] > 0):
        return extract(url, timeout=timeout, ua=_BOT_UA, deadline=deadline, proxy=proxy)

    return FacebookMetadata(
        url=url,
        id=metrics["id"],
        post_type=_detect_type(url),
        caption=metrics["caption"],
        author_name=metrics["author_name"],
        like=metrics["like"],
        comment=metrics["comment"],
        share=metrics["share"],
        view=metrics["view"],
        duration=metrics["duration"],
        create_time=metrics["create_time"],
        thumbnail=metrics["thumbnail"],
        source_engine="curl_cffi_nologin",
        crawled_at=int(time.time()),
    )
