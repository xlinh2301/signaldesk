"""
Lightweight engine using TikTok's official oEmbed endpoint.
No cookies / no browser required. Trade-off: NO engagement metrics
(view/like/comment/share are unavailable). Use as last-resort fallback
for basic metadata (caption, author, thumbnail, music, hashtags).

oEmbed spec: https://www.tiktok.com/oembed?url=<video_url>
"""
from __future__ import annotations
import re
import time
import httpx

from .schema import TikTokMetadata


_OEMBED_URL = 'https://www.tiktok.com/oembed'
_MUSIC_RE = re.compile(r'>♬\s*(.+?)\s*</a>')
_HASHTAG_RE = re.compile(r'#(\w+)')


def extract(url: str, timeout: float = 10.0, proxy: str | None = None) -> TikTokMetadata:
    resp = httpx.get(
        _OEMBED_URL,
        params={'url': url},
        headers={'User-Agent': 'Mozilla/5.0 (compatible; tiktok-meta-svc/0.1)'},
        timeout=timeout,
        follow_redirects=True,
        proxy=proxy,
    )
    resp.raise_for_status()
    data = resp.json()

    if data.get('code') and data['code'] != 200:
        raise ValueError(f"oEmbed error: {data}")

    html = data.get('html', '')
    music_m = _MUSIC_RE.search(html)
    music = music_m.group(1).strip() if music_m else None

    title = data.get('title') or ''
    hashtags = _HASHTAG_RE.findall(title)

    video_id = str(data.get('embed_product_id') or '')

    return TikTokMetadata(
        url=url,
        id=video_id,
        caption=title,
        author_username=data.get('author_unique_id'),
        author_nickname=data.get('author_name'),
        view=None,    # not available via oEmbed
        like=None,
        comment=None,
        share=None,
        save=None,
        duration_sec=None,
        create_time=None,
        music=music,
        hashtags=hashtags,
        thumbnail=data.get('thumbnail_url'),
        video_url=None,   # oEmbed only gives embed HTML, not direct stream
        source_engine='oembed',
        crawled_at=int(time.time()),
    )
