"""
TikTok profile crawler — extracts all public videos from a @username profile.
Uses yt-dlp flat-playlist (fast, no per-video request) + rule-based booking detection.
"""
from __future__ import annotations
import re
import subprocess
import sys
import os
import time
from dataclasses import dataclass, field
from typing import Optional

# ── Booking detection ────────────────────────────────────────────────────────

# Hard booking signals — any match → booking
BOOKING_KEYWORDS = {
    '#ad', '#ads', '#sponsored', '#sponsoredpost', '#paidpartnership',
    '#pr', '#prpackage', '#gifted', '#giftedbybrand',
    '#quangcao', '#qc', '#quatang', '#duoctagthuonghieu',
    '#collab', '#collaboration', '#partner', '#brandpartner',
    '#hoptac', '#hoptacquangcao', '#hoptacthuonghieu',  # VN: hợp tác
    '#review', '#reviewdanhgia',
    '#booking', '#taotro', '#nhanquang',
    '#thegioididong', '#bachhoaxanh', '#vinmart', '#coopmart',  # major VN retailers
}

# Partial prefix match for booking keywords (lowercase, no #)
BOOKING_PREFIXES = (
    'hoptac',       # hoptacthegioididong, hoptacvivo, ...
    'quangcao',
    'thuonghieu',
)

# Campaign-pattern signals (common campaign suffix/prefix patterns in VN)
CAMPAIGN_PATTERNS = [
    r'#[A-Z][a-z]+[A-Z]',           # camelCase: #HDBank, #CocaCola
    r'#[A-Z]{2,}[a-z]',             # CAPS prefix: #HDBank
    r'#[a-z]+[A-Z][a-z0-9]+',       # lowercase-start camelCase: #vivoY21d, #iphoneX
    r'#\w+[Cc]ampaign\w*',
    r'#\w+[Ss]ale\w*',
    r'#\w+[Kk]huyen[Mm]ai\w*',
    r'#\w+[Cc]holaugia\w*',
    r'#\w+[Cc]ollection\w*',
]

# Common organic Vietnamese hashtags to NOT flag as booking
ORGANIC_WHITELIST = {
    '#fyp', '#foryou', '#viral', '#trending', '#xuhuong',
    '#tiktok', '#funny', '#comedy', '#cute', '#food', '#travel',
    '#vietnam', '#vn', '#saigon', '#hanoi', '#hcm',
    '#gauthitheo', '#mientay', '#choankhuong', '#tiengiang',
    '#review',  # review alone is ambiguous — context matters
}


def classify_booking(caption: str, hashtags: list[str]) -> str:
    """
    Returns: 'booking' | 'organic' | 'uncertain'
    """
    cap_lower = caption.lower()
    tags_lower = {f'#{t.lower()}' for t in hashtags}
    tags_raw = {f'#{t}' for t in hashtags}

    # Hard booking keyword match
    for kw in BOOKING_KEYWORDS:
        if kw in tags_lower or kw in cap_lower:
            return 'booking'

    # Prefix match — e.g. #hoptacthegioididong contains 'hoptac'
    for tag_lower in tags_lower:
        name = tag_lower[1:]  # strip #
        for prefix in BOOKING_PREFIXES:
            if name.startswith(prefix):
                return 'booking'

    # Campaign pattern match (camelCase / mixed-case brand hashtags)
    for tag in tags_raw:
        if tag.lower() in ORGANIC_WHITELIST:
            continue
        for pat in CAMPAIGN_PATTERNS:
            if re.search(pat, tag):
                return 'booking'

    # Brand-like hashtag: contains digits + letters in caps (e.g. #HDBank2024)
    for tag in tags_raw:
        if tag.lower() in ORGANIC_WHITELIST:
            continue
        name = tag[1:]  # strip #
        if re.match(r'^[A-Z]', name) and len(name) >= 5 and re.search(r'[a-z]', name):
            # Looks like a brand name, not a common Vietnamese word
            if not re.match(r'^(Viet|Viet|Nam|Hang|Mua|Ban|Tet|Chuc|Hanh|Phuc)', name):
                return 'uncertain'

    return 'organic'


# ── Video extraction ─────────────────────────────────────────────────────────

@dataclass
class TikTokVideo:
    id: str
    url: str
    caption: str
    hashtags: list[str]
    view: Optional[int]
    like: Optional[int]
    comment: Optional[int]
    share: Optional[int]
    save: Optional[int]
    er: Optional[float]
    booking: str          # 'booking' | 'organic' | 'uncertain'
    upload_date: Optional[str]
    author: str
    channel: Optional[str]     # display name
    duration: Optional[int]    # seconds
    timestamp: Optional[int]   # unix timestamp
    width: Optional[int]
    height: Optional[int]


def _calc_er(like, comment, share, view) -> Optional[float]:
    total = (like or 0) + (comment or 0) + (share or 0)
    if view and view > 0:
        return round(total / view * 100, 4)
    return None


def _safe_int(v) -> Optional[int]:
    try:
        return int(v) if v not in (None, '', 'NA', 'none', 'None') else None
    except (ValueError, TypeError):
        return None


def crawl_profile(profile_url: str, limit: Optional[int] = 100,
                  proxy: Optional[str] = None) -> tuple[str, list[TikTokVideo]]:
    """
    Crawl a TikTok profile and return (author_username, list_of_videos).
    limit=None means all videos. proxy routes yt-dlp through a residential proxy
    (datacenter IPs are blocked by TikTok in production).
    """
    username = re.sub(r'^@', '', profile_url.rstrip('/').split('@')[-1].split('?')[0])
    url = f'https://www.tiktok.com/@{username}'

    cmd = [
        sys.executable, '-m', 'yt_dlp',
        '--flat-playlist',
        '--print', '%(id)s\t%(view_count)s\t%(like_count)s\t%(comment_count)s\t%(repost_count)s\t%(save_count)s\t%(upload_date)s\t%(timestamp)s\t%(duration)s\t%(width)s\t%(height)s\t%(channel)s\t%(description)s',
        '--no-warnings',
        '--quiet',
    ]
    if proxy:
        cmd += ['--proxy', proxy]
    if limit:
        cmd += ['--playlist-end', str(limit)]
    cmd.append(url)

    result = subprocess.run(
        cmd,
        capture_output=True, text=True, timeout=300,
        cwd=os.path.join(os.path.dirname(__file__), '../../'),
    )

    if result.returncode != 0 and not result.stdout.strip():
        stderr = result.stderr.strip()
        if 'private' in stderr.lower() or 'embedding disabled' in stderr.lower():
            raise RuntimeError(f"Profile @{username} là tài khoản private hoặc đã tắt tính năng này")
        raise RuntimeError(f"Không thể crawl profile @{username}: {stderr[:200]}")

    videos: list[TikTokVideo] = []
    author_display: str = username
    for line in result.stdout.strip().split('\n'):
        if not line.strip():
            continue
        parts = line.split('\t', 12)
        if len(parts) < 13:
            continue
        vid_id, view_s, like_s, comment_s, share_s, save_s, date_s, ts_s, dur_s, w_s, h_s, channel_s, description = parts

        view    = _safe_int(view_s)
        like    = _safe_int(like_s)
        comment = _safe_int(comment_s)
        share   = _safe_int(share_s)
        save    = _safe_int(save_s)
        ts      = _safe_int(ts_s)
        dur     = _safe_int(dur_s)
        width   = _safe_int(w_s)
        height  = _safe_int(h_s)
        channel = channel_s.strip() if channel_s and channel_s not in ('NA', 'none', 'None') else None
        if channel:
            author_display = channel
        hashtags = re.findall(r'#(\w+)', description)

        videos.append(TikTokVideo(
            id=vid_id,
            url=f'https://www.tiktok.com/@{username}/video/{vid_id}',
            caption=description,
            hashtags=hashtags,
            view=view,
            like=like,
            comment=comment,
            share=share,
            save=save,
            er=_calc_er(like, comment, share, view),
            booking=classify_booking(description, hashtags),
            upload_date=date_s if date_s and date_s not in ('NA', 'none', 'None') else None,
            author=username,
            channel=channel,
            duration=dur,
            timestamp=ts,
            width=width,
            height=height,
        ))

    # Sort by ER% descending (None last)
    videos.sort(key=lambda v: v.er or -1, reverse=True)
    return author_display, videos
