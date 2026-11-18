"""URL normalizer: resolve short URLs → canonical TikTok video URL."""
from __future__ import annotations
import re
import httpx


TIKTOK_VIDEO_RE = re.compile(
    r'https?://(?:www\.|m\.)?tiktok\.com/@[\w.-]+/(?:video|photo)/(\d+)'
)
SHORT_URL_HOSTS = {'vt.tiktok.com', 'vm.tiktok.com', 'tiktok.com', 'www.tiktok.com', 'm.tiktok.com'}


def resolve(url: str, timeout: float = 10.0, proxy: str | None = None) -> str:
    """Follow redirects to get canonical tiktok.com/@user/video/ID URL."""
    parsed_host = _host(url)
    if parsed_host in SHORT_URL_HOSTS and not TIKTOK_VIDEO_RE.match(url):
        headers = {'User-Agent': 'Mozilla/5.0 (compatible; Googlebot/2.1)'}
        try:
            resp = httpx.head(url, follow_redirects=True, timeout=timeout, proxy=proxy,
                              headers=headers)
            url = str(resp.url)
        except Exception:
            pass
        if not TIKTOK_VIDEO_RE.match(url):
            try:
                resp = httpx.get(url, follow_redirects=True, timeout=timeout, proxy=proxy,
                                 headers=headers)
                url = str(resp.url)
            except Exception:
                pass
    clean = url.split('?')[0].rstrip('/')
    clean = re.sub(r'/photo/(\d+)$', r'/video/\1', clean)
    return clean


def extract_video_id(url: str) -> str | None:
    m = TIKTOK_VIDEO_RE.search(url)
    if m:
        return m.group(1)
    m_id = re.search(r'/(?:video|photo|v)/(\d{15,25})', url)
    return m_id.group(1) if m_id else None


def _host(url: str) -> str:
    try:
        from urllib.parse import urlparse
        return urlparse(url).hostname or ''
    except Exception:
        return ''
