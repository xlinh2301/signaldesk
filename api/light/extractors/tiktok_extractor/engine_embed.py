"""
TikTok Embed engine — no cookies, no browser, full engagement metrics.

Scrapes https://www.tiktok.com/embed/v2/<video_id> which is the public embed
player page. It contains a JSON blob in a <script> tag with:
  - itemInfos:  id, text (caption), createTime, covers, video URLs
  - authorInfos: uniqueId, nickName
  - musicInfos:  musicName, authorName
  - stats block: diggCount (like), playCount (view), commentCount, shareCount

No authentication required; works from datacenter IPs.
"""
from __future__ import annotations
import re
import json
import time
import httpx

from .schema import TikTokMetadata
from .normalizer import extract_video_id

_EMBED_BASE = 'https://www.tiktok.com/embed/v2'

_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Referer': 'https://www.tiktok.com/',
    'Accept-Language': 'en-US,en;q=0.9',
}


def _re_int(field: str, text: str) -> int | None:
    m = re.search(rf'"{field}":(\d+)', text)
    return int(m.group(1)) if m else None


def _re_str(field: str, text: str) -> str | None:
    m = re.search(rf'"{field}":"([^"]*)"', text)
    return m.group(1) if m else None


def _parse_script(text: str) -> dict:
    """Parse the first script that contains diggCount."""
    scripts = re.findall(r'<script[^>]*>(.*?)</script>', text, re.DOTALL)
    for sc in scripts:
        if 'diggCount' not in sc:
            continue
        decoded = sc.encode().decode('unicode_escape', errors='replace')

        # Try full JSON parse (the script is a single JSON object)
        try:
            data = json.loads(sc)
            # navigate: source.data['/embed/v2/<id>'].videoData
            source_data = (
                data.get('source', {})
                    .get('data', {})
            )
            for route_key, route_val in source_data.items():
                if 'videoData' in route_val:
                    return route_val['videoData']
        except Exception:
            pass

        # Fallback: regex extraction from decoded text
        return {'_raw': decoded, '_regex': True}

    return {}


def extract(url: str, timeout: float = 12.0, proxy: str | None = None) -> TikTokMetadata:
    vid = extract_video_id(url)
    if not vid:
        # try to extract from short URL that was already resolved
        m = re.search(r'/(\d{15,25})', url)
        vid = m.group(1) if m else url.split('/')[-1].split('?')[0]

    embed_url = f'{_EMBED_BASE}/{vid}'
    resp = httpx.get(embed_url, headers=_HEADERS, timeout=timeout,
                     follow_redirects=True, proxy=proxy)
    resp.raise_for_status()

    vd = _parse_script(resp.text)
    raw = vd.get('_raw', '')
    use_regex = vd.get('_regex', False)

    if use_regex or not vd:
        # pure regex extraction
        text = raw or resp.text
        item   = {}
        author = {}
        music  = {}
        stats  = {}
    else:
        item   = vd.get('itemInfos', {})
        author = vd.get('authorInfos', {})
        music  = vd.get('musicInfos', {})
        stats  = vd.get('statsV2', vd.get('stats', {}))
        text   = resp.text  # for regex fallback on missing fields

    def _get_int(d: dict, *keys) -> int | None:
        for k in keys:
            v = d.get(k)
            if v is not None:
                try:
                    return int(v)
                except (TypeError, ValueError):
                    pass
        return None

    def _get_str(d: dict, *keys) -> str | None:
        for k in keys:
            v = d.get(k)
            if v:
                return str(v)
        return None

    # Engagement from stats dict or regex fallback
    view    = _get_int(stats, 'playCount')    or _re_int('playCount',    text)
    like    = _get_int(stats, 'diggCount')    or _re_int('diggCount',    text)
    comment = _get_int(stats, 'commentCount') or _re_int('commentCount', text)
    share   = _get_int(stats, 'shareCount')   or _re_int('shareCount',   text)
    save    = _get_int(stats, 'collectCount') or _re_int('collectCount', text)

    caption    = _get_str(item, 'text') or _re_str('text', text)
    create_ts  = _get_int(item, 'createTime') or _re_int('createTime', text)
    username   = _get_str(author, 'uniqueId') or _re_str('uniqueId', text)
    nickname   = _get_str(author, 'nickName', 'nickname') or _re_str('nickName', text)
    music_name = (_get_str(music, 'musicName') or _re_str('musicName', text))
    music_auth = (_get_str(music, 'authorName') or _re_str('authorName', text))
    music_str  = f"{music_name} - {music_auth}" if music_name and music_auth else music_name

    # Covers/thumbnail
    covers = item.get('covers') or []
    thumbnail = covers[-1] if covers else _re_str('thumbnail_url', text)

    # video URL from itemInfos.video.urls
    video_obj  = item.get('video') or {}
    video_urls = video_obj.get('urls') or []
    video_url  = video_urls[0] if video_urls else None
    duration   = _get_int(video_obj, 'duration') or _re_int('duration', text)

    # hashtags from caption
    hashtags = re.findall(r'#(\w+)', caption or '')

    return TikTokMetadata(
        url=url,
        id=vid,
        caption=caption,
        author_username=username,
        author_nickname=nickname,
        view=view,
        like=like,
        comment=comment,
        share=share,
        save=save,
        duration_sec=duration,
        create_time=create_ts,
        music=music_str,
        hashtags=hashtags,
        thumbnail=thumbnail,
        video_url=video_url,
        source_engine='embed',
        crawled_at=int(time.time()),
    )
