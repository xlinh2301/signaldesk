"""TikTok extraction — ported from SM-Enrich so Braintic crawls natively.

Single video: `runner.run(url)` (yt-dlp → oembed → embed fallback chain).
Profile:      `engine_tt_profile.crawl_profile(url, limit)` (yt-dlp).
"""
