"""
TikTok profile stats — follower/following/heart/video counts + bio + verified.

yt-dlp's TikTok extractor never exposes these (it's a video extractor, not a
profile one), so we scrape the profile page's own rehydration payload
(`__UNIVERSAL_DATA_FOR_REHYDRATION__`), the same JSON the site itself uses to
render the profile header.
"""
from __future__ import annotations
import re
import json
from typing import Optional

import httpx

_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/125.0.0.0 Safari/537.36'
    ),
    'Accept-Language': 'en-US,en;q=0.9',
}

_SCRIPT_RE = re.compile(
    r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
    re.DOTALL,
)


def get_stats(username: str, timeout: float = 15.0, proxy: Optional[str] = None) -> Optional[dict]:
    """Fetch follower/following/heart/video counts for a TikTok @handle.

    Returns None if the account doesn't exist or the payload can't be parsed
    (private accounts still return stats — TikTok doesn't hide the header).
    """
    handle = username.strip().lstrip('@')
    url = f'https://www.tiktok.com/@{handle}'
    resp = httpx.get(url, headers=_HEADERS, timeout=timeout, follow_redirects=True, proxy=proxy)
    resp.raise_for_status()

    m = _SCRIPT_RE.search(resp.text)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
        detail = data['__DEFAULT_SCOPE__']['webapp.user-detail']
    except (KeyError, json.JSONDecodeError):
        return None

    if detail.get('statusCode'):  # non-zero → user not found / removed
        return None

    user = detail.get('userInfo', {}).get('user', {})
    stats = detail.get('userInfo', {}).get('stats', {})
    if not user:
        return None

    return {
        'username': user.get('uniqueId', handle),
        'nickname': user.get('nickname'),
        'bio': user.get('signature'),
        'verified': user.get('verified'),
        'private': user.get('privateAccount'),
        'follower_count': stats.get('followerCount'),
        'following_count': stats.get('followingCount'),
        'heart_count': stats.get('heartCount'),
        'video_count': stats.get('videoCount'),
        'profile_url': url,
    }
