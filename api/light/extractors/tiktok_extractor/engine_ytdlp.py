"""Primary extraction engine using yt-dlp (no browser required)."""
from __future__ import annotations
import re
import time
from typing import Optional

from .schema import TikTokMetadata


def _int(v) -> Optional[int]:
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _hashtags_from_desc(desc: str) -> list[str]:
    return re.findall(r'#(\w+)', desc or '')


def extract(url: str, cookies_file: Optional[str] = None,
            sleep_requests: float = 0.0, proxy: Optional[str] = None) -> TikTokMetadata:
    try:
        import yt_dlp
    except ImportError:
        raise RuntimeError("yt-dlp is not installed. Run: pip install yt-dlp")

    ydl_opts: dict = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'extract_flat': False,
        # yt-dlp has no timeout by default — a single hung connection can
        # block this call (and the batch worker slot waiting on it)
        # indefinitely. embed/oembed already bound theirs at 12s/10s.
        'socket_timeout': 15,
        'http_headers': {
            'User-Agent': (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/125.0.0.0 Safari/537.36'
            ),
            'Referer': 'https://www.tiktok.com/',
        },
        'extractor_args': {'tiktok': {'webpage_download': ['true']}},
    }
    if cookies_file:
        ydl_opts['cookiefile'] = cookies_file
    if sleep_requests > 0:
        ydl_opts['sleep_requests'] = sleep_requests
    if proxy:
        ydl_opts['proxy'] = proxy

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if info is None:
        raise ValueError(f"yt-dlp returned None for {url}")

    # best thumbnail: highest resolution
    thumbnails = info.get('thumbnails') or []
    thumb_url = None
    if thumbnails:
        best = max(thumbnails, key=lambda t: (t.get('width') or 0) * (t.get('height') or 0))
        thumb_url = best.get('url')
    if not thumb_url:
        thumb_url = info.get('thumbnail')

    # direct video url from best format
    video_url = None
    formats = info.get('formats') or []
    mp4_fmts = [f for f in formats if (f.get('ext') == 'mp4') and f.get('url')]
    if mp4_fmts:
        best_fmt = max(mp4_fmts, key=lambda f: f.get('height') or 0)
        video_url = best_fmt.get('url')

    desc = info.get('description') or info.get('title') or ''
    hashtags = _hashtags_from_desc(desc)

    music = None
    if info.get('track') and info.get('artist'):
        music = f"{info['track']} - {info['artist']}"
    elif info.get('music_title'):
        music = info['music_title']

    return TikTokMetadata(
        url=info.get('webpage_url') or url,
        id=str(info.get('id') or ''),
        caption=desc,
        # uploader_id is the numeric ID; channel is the handle (@therock → therock)
        author_username=(
            info.get('channel') or
            info.get('uploader_id') or
            info.get('uploader')
        ),
        author_nickname=info.get('uploader') or info.get('creator'),
        view=_int(info.get('view_count')),
        like=_int(info.get('like_count')),
        comment=_int(info.get('comment_count')),
        share=_int(info.get('repost_count')),
        save=_int(info.get('collect_count')),  # available in newer yt-dlp builds
        duration_sec=info.get('duration'),
        create_time=_int(info.get('timestamp')),
        music=music,
        hashtags=hashtags,
        thumbnail=thumb_url,
        video_url=video_url,
        source_engine='yt-dlp',
        crawled_at=int(time.time()),
    )
