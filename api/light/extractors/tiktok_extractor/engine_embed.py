"""
TikTok SSR / Embed engine — no cookies, no browser, full engagement metrics.

Primary strategy:
  Fetches https://www.tiktok.com/@_/video/<video_id> using a link-expanding bot
  User-Agent (`Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)`),
  which bypasses SlardarWAF and returns `<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__">`
  containing `webapp.video-detail.itemInfo.itemStruct` with `statsV2` / `stats`.

Secondary fallback:
  Scrapes https://www.tiktok.com/embed/v2/<video_id> in case legacy SSR embed
  payloads are returned.
"""
from __future__ import annotations
import re
import json
import time
import httpx

from .schema import TikTokMetadata
from .normalizer import extract_video_id

_EMBED_BASE = 'https://www.tiktok.com/embed/v2'

_BOT_HEADERS = {
    'User-Agent': 'Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}

_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Referer': 'https://www.tiktok.com/',
    'Accept-Language': 'en-US,en;q=0.9',
}

_REHYDRATION_RE = re.compile(
    r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
    re.DOTALL,
)


def _re_int(field: str, text: str) -> int | None:
    m = re.search(rf'"{field}":"?(\d+)"?', text)
    return int(m.group(1)) if m else None


def _re_str(field: str, text: str) -> str | None:
    m = re.search(rf'"{field}":"([^"]*)"', text)
    return m.group(1) if m else None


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


def _extract_from_rehydration(url: str, vid: str, html_text: str) -> TikTokMetadata | None:
    m = _REHYDRATION_RE.search(html_text)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
    except Exception:
        return None

    scope = data.get('__DEFAULT_SCOPE__', {})
    detail = scope.get('webapp.video-detail', {})
    item = detail.get('itemInfo', {}).get('itemStruct') or {}
    if not item:
        return None

    stats = item.get('statsV2') or item.get('stats') or {}
    fallback_stats = item.get('stats') or {}
    author = item.get('author') or {}
    music = item.get('music') or {}
    video_obj = item.get('video') or {}

    view = _get_int(stats, 'playCount') if _get_int(stats, 'playCount') is not None else _get_int(fallback_stats, 'playCount')
    like = _get_int(stats, 'diggCount') if _get_int(stats, 'diggCount') is not None else _get_int(fallback_stats, 'diggCount')
    comment = _get_int(stats, 'commentCount') if _get_int(stats, 'commentCount') is not None else _get_int(fallback_stats, 'commentCount')
    share = _get_int(stats, 'shareCount') if _get_int(stats, 'shareCount') is not None else _get_int(fallback_stats, 'shareCount')
    save = _get_int(stats, 'collectCount') if _get_int(stats, 'collectCount') is not None else _get_int(fallback_stats, 'collectCount')

    if all(v is None for v in (view, like, comment, share)):
        return None

    caption = _get_str(item, 'desc')
    if not caption and isinstance(item.get('imagePost'), dict):
        caption = _get_str(item['imagePost'], 'title')
    if caption is None:
        caption = ''

    create_ts = _get_int(item, 'createTime')
    username = _get_str(author, 'uniqueId')
    nickname = _get_str(author, 'nickname', 'nickName')
    music_name = _get_str(music, 'title', 'musicName')
    music_auth = _get_str(music, 'authorName')
    music_str = f"{music_name} - {music_auth}" if music_name and music_auth else music_name

    thumbnail = _get_str(video_obj, 'originCover', 'cover')
    video_url = _get_str(video_obj, 'playAddr', 'downloadAddr')
    duration = _get_int(video_obj, 'duration')
    hashtags = re.findall(r'#(\w+)', caption or '')

    return TikTokMetadata(
        url=url,
        id=str(item.get('id') or vid),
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


def _parse_script(text: str) -> dict:
    """Parse the first script that contains diggCount."""
    scripts = re.findall(r'<script[^>]*>(.*?)</script>', text, re.DOTALL)
    for sc in scripts:
        if 'diggCount' not in sc:
            continue
        decoded = sc.encode().decode('unicode_escape', errors='replace')

        try:
            data = json.loads(sc)
            source_data = (
                data.get('source', {})
                    .get('data', {})
            )
            for route_key, route_val in source_data.items():
                if 'videoData' in route_val:
                    return route_val['videoData']
        except Exception:
            pass

        return {'_raw': decoded, '_regex': True}

    return {}


def extract(url: str, timeout: float = 12.0, proxy: str | None = None) -> TikTokMetadata:
    vid = extract_video_id(url)
    if not vid:
        m = re.search(r'/(\d{15,25})', url)
        vid = m.group(1) if m else url.split('/')[-1].split('?')[0]

    # 1. Primary: SSR __UNIVERSAL_DATA_FOR_REHYDRATION__ via link-expanding bot UA
    rehydration_url = f'https://www.tiktok.com/@_/video/{vid}'
    try:
        resp_ssr = httpx.get(
            rehydration_url,
            headers=_BOT_HEADERS,
            timeout=timeout,
            follow_redirects=True,
            proxy=proxy,
        )
        if resp_ssr.status_code == 200:
            meta = _extract_from_rehydration(url, vid, resp_ssr.text)
            if meta is not None:
                return meta
    except Exception:
        pass

    # 2. Secondary fallback: legacy /embed/v2/<vid>
    embed_url = f'{_EMBED_BASE}/{vid}'
    resp = httpx.get(embed_url, headers=_HEADERS, timeout=timeout,
                     follow_redirects=True, proxy=proxy)
    resp.raise_for_status()

    vd = _parse_script(resp.text)
    raw = vd.get('_raw', '')
    use_regex = vd.get('_regex', False)

    if use_regex or not vd:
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
        text   = resp.text

    view    = _get_int(stats, 'playCount')    if _get_int(stats, 'playCount') is not None    else _re_int('playCount',    text)
    like    = _get_int(stats, 'diggCount')    if _get_int(stats, 'diggCount') is not None    else _re_int('diggCount',    text)
    comment = _get_int(stats, 'commentCount') if _get_int(stats, 'commentCount') is not None else _re_int('commentCount', text)
    share   = _get_int(stats, 'shareCount')   if _get_int(stats, 'shareCount') is not None   else _re_int('shareCount',   text)
    save    = _get_int(stats, 'collectCount') if _get_int(stats, 'collectCount') is not None else _re_int('collectCount', text)

    if all(v is None for v in (view, like, comment, share)):
        raise ValueError(f"TikTok embed/SSR returned no engagement metrics for video {vid}")

    caption    = _get_str(item, 'text') or _re_str('text', text)
    create_ts  = _get_int(item, 'createTime') or _re_int('createTime', text)
    username   = _get_str(author, 'uniqueId') or _re_str('uniqueId', text)
    nickname   = _get_str(author, 'nickName', 'nickname') or _re_str('nickName', text)
    music_name = (_get_str(music, 'musicName') or _re_str('musicName', text))
    music_auth = (_get_str(music, 'authorName') or _re_str('authorName', text))
    music_str  = f"{music_name} - {music_auth}" if music_name and music_auth else music_name

    covers = item.get('covers') or []
    thumbnail = covers[-1] if covers else _re_str('thumbnail_url', text)

    video_obj  = item.get('video') or {}
    video_urls = video_obj.get('urls') or []
    video_url  = video_urls[0] if video_urls else None
    duration   = _get_int(video_obj, 'duration') or _re_int('duration', text)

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
